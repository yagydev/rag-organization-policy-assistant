import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import chromadb

# No OpenAI client in these tests.
with patch.dict(sys.modules, {"ingestion.embeddings.embedder": MagicMock()}):
    from ingestion.indexing import uploader
    from ingestion.processing.file_loader import load_file
    from ingestion.processing.text_cleaner import clean_text


def embed(chunks, **_):
    return [dict(c, embedding=[1.0, 0.0]) for c in chunks]


class IngestionTests(unittest.TestCase):
    """Against a real Chroma collection in a temporary folder; only the embeddings are fake."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "raw"
        self.root.mkdir()
        self.file = self.root / "b.txt"
        self.file.write_text("first version")
        client = chromadb.PersistentClient(path=tmp.name + "/db")
        self.collection = client.get_or_create_collection("test_chunks", metadata={"hnsw:space": "cosine"})
        self.embed = MagicMock(side_effect=embed)
        for name, value in (("get_collection", lambda: self.collection), ("generate_embeddings_for_chunks", self.embed),
                            ("CHROMA_PERSIST_PATH", tmp.name + "/db")):
            patcher = patch.object(uploader, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def live(self):
        found = self.collection.get(where={"is_current": "True"})
        return sorted((m["document_name"], m["version"], d) for m, d in zip(found["metadatas"], found["documents"]))

    def registry(self):
        registry = uploader.open_registry()
        self.addCleanup(registry.close)
        return registry

    def test_unchanged_is_skipped_and_a_change_makes_a_new_version(self):
        self.assertEqual(uploader.ingest_all_files(self.root)["indexed"], 1)
        self.assertEqual(uploader.ingest_all_files(self.root)["unchanged"], 1)
        self.assertEqual(self.embed.call_count, 1)
        self.file.write_text("second version")
        uploader.ingest_all_files(self.root)
        self.assertEqual(self.live(), [("b.txt", "2", "second version")])
        self.assertEqual(self.collection.count(), 1)

    def test_previous_version_stays_until_the_new_one_is_complete(self):
        uploader.ingest_all_files(self.root)
        self.file.write_text("second version")
        with patch.object(self.collection, "update", side_effect=RuntimeError("stopped")):
            with self.assertRaises(RuntimeError):
                uploader.ingest_all_files(self.root)
        self.assertEqual(self.live(), [("b.txt", "1", "first version")])
        self.assertEqual(self.registry().summary()[1][0][:2], ("b.txt", "FAILED"))
        uploader.ingest_all_files(self.root)
        self.assertEqual(self.live(), [("b.txt", "2", "second version")])
        self.assertEqual(self.collection.count(), 1)
        self.assertEqual(self.registry().summary(), ({"ACTIVE": 1}, []))

    def test_department_change_needs_no_new_embeddings(self):
        uploader.ingest_all_files(self.root)
        (self.root.parent / "departments.json").write_text('{"Risk": ["b.*"]}')
        self.assertEqual(uploader.ingest_all_files(self.root)["reassigned"], 1)
        self.assertEqual(self.collection.get()["metadatas"][0]["department"], "Risk")
        self.assertEqual(self.embed.call_count, 1)

    def test_unreadable_file_is_listed_as_failed(self):
        self.file.write_text("")
        with self.assertRaises(RuntimeError):
            uploader.ingest_all_files(self.root)
        self.assertEqual(self.registry().summary()[1][0][:2], ("b.txt", "FAILED"))

    def test_already_indexed_text_is_recorded_without_embedding(self):
        self.collection.add(ids=["b.txt::chunk_0001"], embeddings=[[1.0, 0.0]], documents=["first version"],
                            metadatas=[{"document_name": "b.txt", "is_current": "True", "version": "1.0",
                                        "document_id": uploader.document_id_for(self.file)}])
        self.assertEqual(uploader.ingest_all_files(self.root)["adopted"], 1)
        self.embed.assert_not_called()

    def test_prune_previews_before_deleting(self):
        (self.root / "old.txt").write_text("going away")
        uploader.ingest_all_files(self.root)
        (self.root / "old.txt").unlink()
        registry = self.registry()
        self.assertEqual(uploader.remove_deleted_files(self.root, registry=registry), ["old.txt"])
        self.assertEqual(self.collection.count(), 2)
        uploader.remove_deleted_files(self.root, apply=True, registry=registry)
        self.assertEqual(self.collection.count(), 1)
        self.assertEqual(registry.summary()[0], {"ACTIVE": 1, "DELETED": 1})

    def test_prune_refuses_an_empty_folder(self):
        uploader.ingest_all_files(self.root)
        self.file.unlink()
        with self.assertRaises(ValueError):
            uploader.remove_deleted_files(self.root, apply=True)
        self.assertEqual(self.collection.count(), 1)


class ExtractionTests(unittest.TestCase):
    def test_indentation_is_kept(self):
        text = "```\ndef f():\n    return    1\n```"
        self.assertEqual(clean_text(text), "```\ndef f():\n    return 1\n```")

    def test_word_tables_are_read_in_order(self):
        from docx import Document
        doc = Document()
        doc.add_paragraph("before")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).merge(table.cell(0, 1)).text = "Limits"
        table.cell(1, 0).text, table.cell(1, 1).text = "V3", "5 lakh"
        doc.add_paragraph("after")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.docx"
            doc.save(path)
            self.assertEqual(load_file(path)[0]["text"], "before\nLimits\nV3 | 5 lakh\nafter")


if __name__ == "__main__":
    unittest.main()
