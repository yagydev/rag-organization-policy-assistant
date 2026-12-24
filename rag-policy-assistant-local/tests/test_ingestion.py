import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# No OpenAI client or real database in these tests.
with patch.dict(sys.modules, {name: MagicMock() for name in ("chromadb", "ingestion.embeddings.embedder")}):
    from ingestion.indexing import uploader
    from ingestion.processing.file_loader import load_file
    from ingestion.processing.text_cleaner import clean_text


def embed(chunks, **_):
    return [dict(c, embedding=[1.0]) for c in chunks]


@patch.object(uploader, "generate_embeddings_for_chunks", side_effect=embed)
@patch.object(uploader, "get_collection")
class IngestionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "b.txt").write_text("short")

    def test_old_chunks_survive_a_failed_write(self, get, _):
        collection = get.return_value
        collection.get.return_value = {"ids": ["b.txt::chunk_0001", "b.txt::chunk_0002"]}
        collection.upsert.side_effect = RuntimeError("disk full")
        with self.assertRaisesRegex(RuntimeError, "1 of 1 files failed: b.txt"):
            uploader.ingest_all_files(self.root)
        collection.delete.assert_not_called()

    def test_only_obsolete_chunks_are_deleted(self, get, _):
        collection = get.return_value
        collection.get.return_value = {"ids": ["b.txt::chunk_0001", "b.txt::chunk_0002"]}
        uploader.ingest_all_files(self.root)
        collection.delete.assert_called_once_with(ids=["b.txt::chunk_0002"])

    def test_document_id_ignores_other_files(self, get, _):
        get.return_value.get.return_value = {"ids": []}
        uploader.ingest_all_files(self.root)
        first = get.return_value.upsert.call_args.kwargs["metadatas"][0]["document_id"]
        (self.root / "a.txt").write_text("added later")
        uploader.ingest_all_files(self.root)
        self.assertEqual(get.return_value.upsert.call_args.kwargs["metadatas"][0]["document_id"], first)

    def test_prune_previews_before_deleting(self, get, _):
        collection = get.return_value
        collection.get.return_value = {"ids": ["b.txt::1", "old.txt::1"],
                                       "metadatas": [{"document_name": "b.txt"}, {"document_name": "old.txt"}]}
        self.assertEqual(uploader.remove_deleted_files(self.root), ["old.txt"])
        collection.delete.assert_not_called()
        uploader.remove_deleted_files(self.root, apply=True)
        collection.delete.assert_called_once_with(ids=["old.txt::1"])

    def test_prune_refuses_an_empty_folder(self, get, _):
        (self.root / "b.txt").unlink()
        with self.assertRaises(ValueError):
            uploader.remove_deleted_files(self.root, apply=True)
        get.return_value.delete.assert_not_called()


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
