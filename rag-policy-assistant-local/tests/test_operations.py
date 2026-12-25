import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import chromadb

with patch.dict(sys.modules, {"ingestion.embeddings.embedder": MagicMock()}):
    from ingestion.indexing import active, bluegreen, uploader, worker
    from ingestion.processing import ocr
    from ingestion.processing.file_loader import load_file


def embed(chunks, **_):
    return [dict(c, embedding=[1.0, 0.0]) for c in chunks]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "raw"
        self.root.mkdir()
        (self.root / "a.txt").write_text("alpha text")
        self.db = tmp.name + "/db"
        self.embed = MagicMock(side_effect=embed)
        for name, value in (("generate_embeddings_for_chunks", self.embed), ("CHROMA_PERSIST_PATH", self.db),
                            ("CHROMA_COLLECTION_NAME", "policy_chunks")):
            patcher = patch.object(uploader, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)


class WorkerTests(Base):
    def test_changes_are_processed_once(self):
        queue = worker.open_queue()
        self.assertEqual(worker.run_once(self.root, queue), {"indexed": 1})
        self.assertEqual(worker.run_once(self.root, queue), {})
        (self.root / "a.txt").write_text("alpha text, edited")
        self.assertEqual(worker.run_once(self.root, queue), {"indexed": 1})

    def test_passing_errors_are_retried_then_dead_lettered(self):
        queue = worker.open_queue()
        self.embed.side_effect = ConnectionError("offline")
        self.assertEqual(worker.run_once(self.root, queue), {"retrying": 1})
        self.assertEqual(worker.run_once(self.root, queue), {})  # waiting out the backoff
        for later, expected in ((10_000, "retrying"), (20_000, "dead")):
            with patch.object(worker.time, "time", return_value=time.time() + later):
                self.assertEqual(worker.run_once(self.root, queue), {expected: 1})
        self.assertEqual(queue.report()[0], {"DEAD": 1})
        self.embed.side_effect = embed
        self.assertEqual(queue.retry_dead(), 1)
        self.assertEqual(worker.run_once(self.root, queue), {"indexed": 1})

    def test_unreadable_file_is_dead_at_once_and_others_continue(self):
        (self.root / "b.txt").write_text("")
        queue = worker.open_queue()
        self.assertEqual(worker.run_once(self.root, queue), {"indexed": 1, "dead": 1})

    def test_interrupted_job_runs_again(self):
        queue = worker.open_queue()
        queue.scan(self.root)
        queue.set("a.txt", "PROCESSING")
        self.assertEqual(worker.run_once(self.root, queue), {"indexed": 1})


class BlueGreenTests(Base):
    def test_build_switch_and_rollback(self):
        uploader.ingest_all_files(self.root)
        green = bluegreen.build(self.root, "policy_chunks_green")
        self.assertEqual(bluegreen.current()["active"], "policy_chunks")
        bluegreen.switch(green, self.root)
        self.assertEqual(uploader.collection_name(), green)
        self.assertEqual(uploader.ingest_all_files(self.root)["unchanged"], 1)
        self.assertEqual(bluegreen.rollback(), "policy_chunks")

    def test_incomplete_build_cannot_go_live(self):
        uploader.ingest_all_files(self.root)
        self.embed.side_effect = ConnectionError("offline")
        green = bluegreen.build(self.root, "policy_chunks_green")
        with self.assertRaises(ValueError):
            bluegreen.switch(green, self.root)
        self.assertEqual(bluegreen.current()["active"], "policy_chunks")

    def test_running_backend_sees_another_process(self):
        from backend.app.services import chroma_client
        uploader.ingest_all_files(self.root)
        with patch.object(chroma_client.settings, "chroma_persist_path", self.db), \
                patch.object(chroma_client, "_client", chromadb.PersistentClient(path=self.db)):
            collection = chroma_client.get_collection()
            collection.query(query_embeddings=[[1.0, 0.0]], n_results=1)
            write = ("import chromadb,sys;c=chromadb.PersistentClient(path=sys.argv[1]).get_collection('policy_chunks');"
                     "c.add(ids=['z'],embeddings=[[0.0,1.0]],documents=['z'])")
            subprocess.run([sys.executable, "-c", write, self.db], check=True)
            active.registry_path(self.db, "policy_chunks").touch()
            found = chroma_client.get_collection().query(query_embeddings=[[0.0, 1.0]], n_results=1)
        self.assertEqual(found["ids"][0], ["z"])


@unittest.skipUnless(ocr.available(), "needs macOS OCR")
class OcrTests(unittest.TestCase):
    def test_image_and_scanned_pdf_are_read(self):
        draw = '''import AppKit
let size = NSSize(width: 900, height: 220)
let image = NSImage(size: size)
image.lockFocus()
NSColor.white.setFill(); NSRect(origin: .zero, size: size).fill()
("Exposure limit is five lakh" as NSString).draw(at: NSPoint(x: 30, y: 90),
    withAttributes: [.font: NSFont.systemFont(ofSize: 48), .foregroundColor: NSColor.black])
image.unlockFocus()
let bitmap = NSBitmapImageRep(data: image.tiffRepresentation!)!
try! bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
import PDFKit
let pdf = PDFDocument(); pdf.insert(PDFPage(image: image)!, at: 0)
pdf.write(toFile: CommandLine.arguments[2])
'''
        with tempfile.TemporaryDirectory() as tmp:
            script, png, pdf = Path(tmp) / "draw.swift", Path(tmp) / "t.png", Path(tmp) / "t.pdf"
            script.write_text(draw)
            subprocess.run(["swift", str(script), str(png), str(pdf)], check=True, capture_output=True)
            for path in (png, pdf):
                self.assertIn("five lakh", load_file(path)[0]["text"], path.suffix)


if __name__ == "__main__":
    unittest.main()
