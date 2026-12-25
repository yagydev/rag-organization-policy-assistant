import os
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import MagicMock, patch

os.environ["OPEN_ACCESS"] = "false"  # the tests must not depend on the local .env

import chromadb
from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openai import OpenAIError

from backend.app import study
from backend.app.rag import upload_index


class StudyTest(unittest.TestCase):
    def setUp(self):
        # Run the real vector database locally with deterministic test embeddings.
        client = chromadb.EphemeralClient()

        def collection(workspace):
            return client.get_or_create_collection(
                "test-" + workspace, metadata={"hnsw:space": "cosine"}
            )

        self.collection = collection

        def vectors(texts):
            return [[1.0, 0.0] if "refund" in text else [0.0, 1.0] for text in texts]

        self.embeddings = self.enterContext(
            patch.object(upload_index, "embed", side_effect=vectors)
        )
        self.enterContext(
            patch.object(upload_index, "get_upload_collection", side_effect=collection)
        )
        self.enterContext(
            patch.object(study, "get_upload_collection", side_effect=collection)
        )
        self.enterContext(
            patch.object(study, "generate_query_embedding", return_value=[1.0, 0.0])
        )
        self.enterContext(
            patch.object(
                study,
                "retrieve_by_vector",
                return_value=[
                    {
                        "document_name": "shared",
                        "content": "General returns",
                        "score": 0.3,
                    }
                ],
            )
        )

    def test_app_pages_become_cited_evidence(self):
        req = study.Question(
            key="a" * 64,
            query="How do refunds work?",
            search="How do refunds work?",
            context=[
                {
                    "title": "Refund rules",
                    "url": "/kit/refunds#rules",
                    "text": "Refunds are issued to the original payment method within five days.",
                }
            ],
        )
        rows = study.passages(req)
        app = [row for row in rows if row["document_name"].startswith("This app")]
        self.assertEqual(app[0]["document_name"], "This app · Refund rules")
        self.assertEqual(app[0]["section"], "/kit/refunds#rules")
        # Links must stay inside the app, and the list stays short.
        with self.assertRaises(ValueError):
            study.AppPage(title="x", url="https://example.com", text="x")
        with self.assertRaises(ValueError):
            study.Question(
                key="a" * 64, query="q", search="q",
                context=[{"title": "t", "url": "/a", "text": "x"}] * 5,
            )

    def test_private_search_and_delete(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(study, "DATA", Path(tmp)),
        ):
            question = study.Question(
                key="c" * 64, query="money back", search="money back"
            )
            other = study.Question(
                key="d" * 64, query="money back", search="money back"
            )
            doc = "doc-" + "3" * 64
            upload_index.index(
                question, doc, "policy.txt", ["unrelated " * 200 + "refund allowed"]
            )
            upload_index.index(question, doc, "policy.txt", ["refund allowed"])
            self.assertEqual(self.embeddings.call_count, 1)
            self.assertIn("refund", study.passages(question)[0]["content"])
            self.assertEqual(study.passages(other)[0]["document_name"], "shared")
            study.remove(study.Item(key=question.key, id=doc))
            self.assertEqual(self.collection(question.path.stem).count(), 0)
            self.assertEqual(study.passages(question)[0]["document_name"], "shared")
            self.embeddings.side_effect = OpenAIError("offline")
            with self.assertRaises(study.HTTPException):
                upload_index.index(question, doc, "policy.txt", ["refund allowed"])
            self.assertFalse(study.listing(question)["items"])

    def test_browser_scope_and_generation(self):
        app = FastAPI()
        app.include_router(study.router)
        client = TestClient(app)
        key = "a" * 64
        other = "b" * 64
        self.assertIn(
            client.post("/api/study/list", json={"key": key}).status_code, [401, 403]
        )
        app.dependency_overrides[study.get_current_user] = lambda: None

        def post(route, **data):
            return client.post("/api/study/" + route, json={"key": key, **data})

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(study, "DATA", Path(tmp)),
        ):
            self.assertEqual(
                post("save", id="chat-1", title="test", body="invalid").status_code, 400
            )
            snapshot = json.dumps(
                {"title": "test", "messages": [{"role": "user", "content": "hello"}]}
            )
            self.assertTrue(
                post("save", id="chat-1", title="test", body=snapshot).is_success
            )
            self.assertEqual(post("load", id="chat-1").json()["body"], snapshot)
            self.assertEqual(post("load", key=other, id="chat-1").status_code, 404)
            post("remove", id="chat-1")
            self.assertFalse(post("list").json()["items"])
            buf = io.BytesIO()
            doc = Document()
            doc.add_paragraph("refund policy")
            doc.save(buf)
            ids = []
            for filename, data in [
                ("memo.txt", b"refund policy terms"),
                ("test.md", b"refund policy"),
                ("test.docx", buf.getvalue()),
            ]:
                response = client.post(
                    "/api/study/upload?name=" + filename,
                    headers={"X-Study-Key": key},
                    content=data,
                )
                item = response.json()["id"]
                ids.append(item)
                self.assertEqual(post("load", key=other, id=item).status_code, 404)
            combined = ",".join(ids)
            self.assertEqual(
                post(
                    "stream",
                    query="refund",
                    search="refund",
                    document=combined,
                    key=other,
                ).status_code,
                404,
            )
            self.assertEqual(
                post(
                    "stream", query="q", search="q", document=",".join(ids * 2)
                ).status_code,
                422,
            )
            mock = MagicMock()
            mock.__enter__.return_value = iter(
                [
                    Obj(
                        choices=[Obj(delta=Obj(content="answer"))],
                        usage=Obj(prompt_tokens=10, completion_tokens=5),
                    )
                ]
            )
            with patch.object(
                study.groq_client.chat.completions,
                "create",
                side_effect=[
                    mock,
                    Obj(
                        choices=[
                            Obj(
                                message=Obj(
                                    content=json.dumps(
                                        {
                                            "relevant": True,
                                            "grounded": True,
                                            "safe": True,
                                            "sources": [1, 2, 3],
                                        }
                                    )
                                )
                            )
                        ],
                        usage=Obj(prompt_tokens=4, completion_tokens=2),
                    ),
                ],
            ):
                resp = post(
                    "stream", query="refund", search="refund", document=combined
                )
                parts = [json.loads(line) for line in resp.iter_lines()]
                self.assertEqual(
                    {c["document_name"] for c in parts[-1]["citations"]},
                    {"memo.txt", "test.md", "test.docx"},
                )
                self.assertEqual(parts[-2]["delta"], "answer")
                self.assertEqual(parts[-1]["usage"]["output"], 7)
                self.assertIn("refund policy", parts[-1]["citations"][0]["excerpt"])
                self.assertEqual(
                    post("stream", query="q", search="q", model="bad").status_code, 400
                )
