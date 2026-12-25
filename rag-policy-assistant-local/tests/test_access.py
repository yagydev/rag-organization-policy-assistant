import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

for name in ("OPENAI_API_KEY", "GROQ_API_KEY", "API_SECRET_KEY"):
    os.environ.setdefault(name, "test-value")

os.environ["OPEN_ACCESS"] = "false"  # the tests must not depend on the local .env

import chromadb

from backend.app.core.config import Settings
from backend.app.rag.reranker import rerank_results
from backend.app.services import authentication, retrieval
from ingestion.indexing.departments import department_for, load_rules


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = chromadb.PersistentClient(path=tmp.name)
        self.collection = client.get_or_create_collection("test_chunks", metadata={"hnsw:space": "cosine"})
        rows = [
            ("general", "General", "True", "holiday leave policy", [1.0, 0.0]),
            ("kyc", "Compliance", "True", "passport verification XQ17 rule", [0.0, 1.0]),
            ("old", "General", "False", "superseded XQ17 draft", [1.0, 0.0]),
        ]
        self.collection.add(
            ids=[r[0] for r in rows], documents=[r[3] for r in rows], embeddings=[r[4] for r in rows],
            metadatas=[{"department": r[1], "is_current": r[2], "document_name": r[0],
                        "access_level": "Internal Use"} for r in rows])
        for target, value in ((retrieval, lambda: self.collection),):
            patcher = patch.object(target, "get_collection", value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(retrieval.settings, "chroma_persist_path", tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def names(self, **kwargs):
        return [r["document_name"] for r in retrieval.retrieve_by_vector([1.0, 0.0], 5, **kwargs)]

    def test_restricted_and_unpublished_chunks_stay_hidden(self):
        for departments in ((), frozenset({"Risk"})):
            self.assertEqual(self.names(query="XQ17 passport", departments=departments), ["general"])
        self.assertEqual(self.names(), ["general"])
        self.assertEqual(set(self.names(query="XQ17", departments={"Compliance"})), {"general", "kyc"})
        self.assertEqual(set(self.names(query="XQ17", departments=None)), {"general", "kyc"})

    def test_a_restricted_level_is_readable_only_with_the_full_code(self):
        self.collection.add(ids=["board"], documents=["board only XQ17 minutes"], embeddings=[[0.9, 0.1]],
                            metadatas=[{"department": "General", "is_current": "True", "document_name": "board",
                                        "access_level": "Restricted"}])
        # "board" is in the General department, which every limited code reads, but it is Restricted
        for departments in ((), frozenset({"Compliance"})):
            for query in ("", "XQ17 board minutes"):  # vector search, then vector plus keyword search
                self.assertNotIn("board", self.names(query=query, departments=departments))
        self.assertIn("board", self.names(query="XQ17 board minutes", departments=None))

    def test_an_exact_term_lifts_a_chunk_that_vectors_rank_last(self):
        self.assertEqual(self.names(departments=None), ["general", "kyc"])
        rows = retrieval.retrieve_by_vector([1.0, 0.0], 5, query="XQ17", departments=None)
        self.assertEqual([r["document_name"] for r in rerank_results(rows)], ["kyc", "general"])


class CodeTests(unittest.TestCase):
    def test_a_limited_code_reads_only_its_departments(self):
        settings = Settings(api_secret_key="full-access-code", department_access_codes="a-limited-code-123:Risk")
        credentials = lambda token: type("C", (), {"credentials": token})()
        with patch.object(authentication, "settings", settings):
            self.assertIsNone(authentication.get_current_user(credentials("full-access-code")).departments)
            self.assertEqual(authentication.get_current_user(credentials("a-limited-code-123")).departments, {"Risk"})
            with self.assertRaises(Exception):
                authentication.get_current_user(credentials("wrong"))

    def test_open_access_works_only_for_local_origins(self):
        local = Settings(api_secret_key="full-access-code", open_access=True, allowed_origins="http://localhost:5174,http://127.0.0.1:4173")
        hosted = Settings(api_secret_key="full-access-code", open_access=True, allowed_origins="http://localhost:5174,https://example.com")
        off = Settings(api_secret_key="full-access-code", allowed_origins="http://localhost:5174")
        self.assertTrue(local.open_access_active)
        self.assertFalse(hosted.open_access_active)
        self.assertFalse(off.open_access_active)
        with patch.object(authentication, "settings", local):
            self.assertIsNone(authentication.get_current_user(None).departments)
        with patch.object(authentication, "settings", hosted):
            with self.assertRaises(Exception):
                authentication.get_current_user(None)

    def test_short_codes_are_refused(self):
        with self.assertRaises(ValueError):
            Settings(department_access_codes="abc:Risk").access_codes

    def test_department_rules(self):
        rules = {"Compliance": ["*kyc*"], "Risk": ["risk_*"]}
        self.assertEqual(department_for("Bank-KYC.pdf", rules), "Compliance")
        self.assertEqual(department_for("notes.md", rules), "General")
        with self.assertRaises(ValueError):
            department_for("risk_kyc.md", rules)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "departments.json"
            path.write_text('{"Risk": "not-a-list"}')
            with self.assertRaises(ValueError):
                load_rules(path)


if __name__ == "__main__":
    unittest.main()
