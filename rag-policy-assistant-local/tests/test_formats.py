import os
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("OPENAI_API_KEY", "test-value")

from ingestion.embeddings import resilience
from ingestion.indexing import metadata
from ingestion.processing.file_loader import load_file


def workbook(path):
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("xl/workbook.xml", f'<workbook {ns} {rel}><sheets><sheet name="Limits" sheetId="1" r:id="r1"/></sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>')
        book.writestr("xl/sharedStrings.xml", f'<sst {ns}><si><t>Version</t></si><si><t>Limit</t></si><si><t>V3</t></si></sst>')
        book.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData>'
                      '<row><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                      '<row><c r="A2" t="s"><v>2</v></c><c r="B2"><v>500000</v></c></row></sheetData></worksheet>')


class FormatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def text(self, name):
        return load_file(self.root / name)[0]["text"]

    def test_excel_csv_database_and_web_page(self):
        workbook(self.root / "a.xlsx")
        (self.root / "a.csv").write_text("Version,Limit\nV3,500000\n")
        with sqlite3.connect(self.root / "a.db") as db:
            db.execute("CREATE TABLE limits(Version TEXT, Amount INTEGER)")
            db.execute("INSERT INTO limits VALUES('V3', 500000)")
        (self.root / "a.html").write_text("<h1>Policy</h1><script>secret()</script><p>Limit five lakh</p>")
        self.assertEqual(self.text("a.xlsx"), "Sheet: Limits\nVersion: V3 | Limit: 500000")
        self.assertEqual(self.text("a.csv"), "a\nVersion: V3 | Limit: 500000")
        self.assertEqual(self.text("a.db"), "Table: limits\nVersion: V3 | Amount: 500000")
        self.assertEqual(self.text("a.html"), "Policy\nLimit five lakh")

    def test_metadata_is_read_never_invented(self):
        path = self.root / "kyc.md"
        path.write_text("---\npolicy_type: KYC\n---\ntext")
        self.assertEqual(metadata.metadata_for(path, {}),
                         {"policy_type": "KYC", "effective_date": "", "access_level": "Internal Use"})
        board = path.with_name("board.md")
        board.write_text("---\naccess_level: Restricted\n---\ntext")
        self.assertEqual(metadata.metadata_for(board, {})["access_level"], "Restricted")
        board.write_text("---\naccess_level: Secret\n---\ntext")
        with self.assertRaises(ValueError):  # an unknown level is refused, never guessed
            metadata.metadata_for(board, {})
        rules = {"kyc*": {"effective_date": "2026-04-01"}}
        self.assertEqual(metadata.metadata_for(path, rules)["effective_date"], "2026-04-01")
        (self.root / "metadata.json").write_text('{"*": {"effective_date": "April"}}')
        with self.assertRaises(ValueError):
            metadata.load_rules(self.root / "metadata.json")


class ResilienceTests(unittest.TestCase):
    def test_failed_run_resumes_from_saved_batches(self):
        with patch.dict(sys.modules):
            sys.modules.pop("ingestion.embeddings.embedder", None)
            from ingestion.embeddings import embedder
        calls = []

        def create(model, input):
            calls.append(list(input))
            if len(calls) == 2:
                raise KeyError("stopped")
            return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0]) for _ in input])

        chunks = [{"text": f"chunk {i}"} for i in range(4)]
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"CHROMA_PERSIST_PATH": tmp}), \
                patch.object(embedder, "client", MagicMock(embeddings=MagicMock(create=create))):
            with self.assertRaises(KeyError):
                embedder.generate_embeddings_for_chunks(chunks, batch_size=2)
            done = embedder.generate_embeddings_for_chunks(chunks, batch_size=2)
        self.assertEqual(calls, [["chunk 0", "chunk 1"], ["chunk 2", "chunk 3"], ["chunk 2", "chunk 3"]])
        self.assertEqual(len(done), 4)

    def test_retries_then_gives_up(self):
        waits, call = [], MagicMock(side_effect=[ConnectionError(), "ok"])
        self.assertEqual(resilience.with_retries(call, (ConnectionError,), sleep=waits.append), "ok")
        self.assertEqual(len(waits), 1)
        with self.assertRaises(ConnectionError):
            resilience.with_retries(MagicMock(side_effect=ConnectionError()), (ConnectionError,), 3, waits.append)

    def test_pacer_waits_for_its_budget(self):
        now, waits = [0.0], []
        pacer = resilience.Pacer(100, clock=lambda: now[0], sleep=waits.append)
        pacer.wait(["x" * 200])  # 50 tokens: half a minute of budget
        pacer.wait(["x"])
        self.assertEqual(waits, [30.0])


if __name__ == "__main__":
    unittest.main()
