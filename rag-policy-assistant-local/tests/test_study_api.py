import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import MagicMock, patch

from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import study


class StudyTest(unittest.TestCase):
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
            for filename, data in [
                ("test.md", b"refund policy"),
                ("test.docx", buf.getvalue()),
            ]:
                response = client.post(
                    "/api/study/upload?name=" + filename,
                    headers={"X-Study-Key": key},
                    content=data,
                )
                item = response.json()["id"]
                self.assertEqual(post("load", key=other, id=item).status_code, 404)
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
                study.groq_client.chat.completions, "create", return_value=mock
            ):
                resp = post("stream", query="refund", search="refund", document=item)
                parts = [json.loads(line) for line in resp.iter_lines()]
                self.assertEqual(parts[0]["delta"], "answer")
                self.assertEqual(parts[1]["usage"]["output"], 5)
                self.assertIn("refund policy", parts[1]["citations"][0]["excerpt"])
                self.assertEqual(
                    post("stream", query="q", search="q", model="bad").status_code, 400
                )
