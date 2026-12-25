"""Authenticated study routes. A random browser key isolates shared-code users."""

import hashlib
import io
import json
import logging
import os
import re
import sqlite3
import time
import zipfile
from contextlib import closing
from pathlib import Path

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from groq import RateLimitError
from openai import OpenAIError
from pydantic import BaseModel, Field, ValidationError

from backend.app.core.config import settings
from backend.app.rag import quality
from backend.app.rag.citation_builder import build_citations
from backend.app.rag.upload_index import index, ready_sources, search_uploads
from backend.app.services.authentication import AuthenticatedUser, get_current_user
from backend.app.services.chroma_client import get_upload_collection
from backend.app.services.groq_client import groq_client
from backend.app.services.observability import metrics, observe
from backend.app.services.openai_client import generate_query_embedding
from backend.app.services.rate_limiter import enforce_rate_limit
from backend.app.services.retrieval import retrieve_by_vector

router = APIRouter(
    prefix="/api/study",
    dependencies=[Depends(enforce_rate_limit), Depends(get_current_user)],
)
models = list(dict.fromkeys([settings.groq_chat_model, "openai/gpt-oss-20b"]))
DATA = Path(os.getenv("ASK_DATA_DIR", str(Path.home() / ".ask-study")))


class Scope(BaseModel):
    key: str = Field(pattern=r"^[a-f0-9]{64}$")

    @property
    def path(self):
        return DATA / (hashlib.sha256(self.key.encode()).hexdigest() + ".sqlite")

    def db(self):
        DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY, title TEXT, body TEXT)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS indexed(id TEXT PRIMARY KEY,model TEXT NOT NULL)"
        )
        return conn


class Item(Scope):
    id: str = Field(pattern=r"^(chat|doc)-[A-Za-z0-9_-]{1,100}$")


class Save(Item):
    title: str = Field(max_length=100)
    body: str = Field(max_length=2_000_000)


@router.post("/list")
def listing(req: Scope):
    if not req.path.exists():
        return {"models": models, "items": []}
    with closing(req.db()) as db:
        return {
            "models": models,
            "items": [
                {
                    "id": k,
                    "title": v,
                    "indexed": model == settings.openai_embedding_model,
                }
                for k, v, model in db.execute(
                    "SELECT items.id,title,indexed.model FROM items LEFT JOIN indexed USING(id) ORDER BY items.rowid DESC"
                )
            ],
        }


@router.post("/save")
def save(req: Save):
    if not req.id.startswith("chat-"):
        raise HTTPException(400, "Invalid chat ID")
    try:
        chat = json.loads(req.body)
        if (
            not isinstance(chat, dict)
            or not isinstance(chat.get("title"), str)
            or not isinstance(chat.get("messages"), list)
        ):
            raise TypeError()
        if any(
            not isinstance(m, dict)
            or m.get("role") not in ("user", "assistant", "error")
            or not isinstance(m.get("content"), str)
            for m in chat["messages"]
        ):
            raise ValueError()
    except (ValueError, TypeError, RecursionError):
        raise HTTPException(400, "Invalid chat snapshot")
    with closing(req.db()) as db, db:
        db.execute(
            "INSERT OR REPLACE INTO items VALUES(?,?,?)", (req.id, req.title, req.body)
        )
    return {"ok": True}


@router.post("/load")
def load(req: Item):
    if not req.path.exists():
        raise HTTPException(404, "Saved item unavailable")
    with closing(req.db()) as db:
        row = db.execute(
            "SELECT title,body FROM items WHERE id=?", (req.id,)
        ).fetchone()
    if not row:
        raise HTTPException(404, "Saved item unavailable")
    return {"title": row[0], "body": row[1]}


@router.post("/remove")
def remove(req: Item):
    if not req.path.exists():
        return {"ok": True}
    with closing(req.db()) as db, db:
        if req.id.startswith("doc-"):
            db.execute("DELETE FROM indexed WHERE id=?", (req.id,))
            get_upload_collection(req.path.stem).delete(where={"document_id": req.id})
        db.execute("DELETE FROM items WHERE id=?", (req.id,))
    return {"ok": True}


def extract(raw, name):
    stream = io.BytesIO(raw)
    if name.lower().endswith(".pdf"):
        from pypdf import PdfReader

        pdf = PdfReader(stream)
        if len(pdf.pages) > 150:
            raise ValueError()
        return [page.extract_text() or "" for page in pdf.pages]
    if name.lower().endswith(".docx"):
        from docx import Document

        with zipfile.ZipFile(stream) as archive:
            if sum(i.file_size for i in archive.infolist()) > 20_000_000:
                raise ValueError()
        doc = Document(stream)
        return [
            "\n".join(
                [p.text for p in doc.paragraphs]
                + [
                    " | ".join(c.text for c in r.cells)
                    for t in doc.tables
                    for r in t.rows
                ]
            )
        ]
    if name.lower().endswith((".md", ".markdown", ".txt")):
        return [raw.decode("utf-8-sig")]
    raise ValueError()


@router.post("/upload")
async def upload(request: Request, name: str):
    from starlette.concurrency import run_in_threadpool

    scope = (
        Scope(key=request.headers.get("x-study-key", ""))
        if re.fullmatch("[a-f0-9]{64}", request.headers.get("x-study-key", ""))
        else None
    )
    if not scope or len(name) > 160:
        raise HTTPException(400, "Invalid upload")
    raw = bytearray()
    async for block in request.stream():
        raw.extend(block)
        if len(raw) > 5_000_000:
            raise HTTPException(413, "Maximum file size is 5 MB")
    try:
        pages = await run_in_threadpool(extract, raw, name)
    except Exception:  # noqa: BLE001 - document parsers expose different malformed input errors
        raise HTTPException(
            400, "Use a readable PDF (up to 150 pages), DOCX, TXT or Markdown file."
        )
    if not any(p.strip() for p in pages) or sum(map(len, pages)) > 500_000:
        raise HTTPException(
            400, "Use a text document with 1 to 500,000 characters. Scans require OCR."
        )
    if quality.SECRET.search(name) or any(
        quality.SECRET.search(page) for page in pages
    ):
        raise HTTPException(
            400, "Remove sensitive credentials before indexing this document."
        )
    doc = "doc-" + hashlib.sha256(raw).hexdigest()
    await run_in_threadpool(index, scope, doc, name, pages)
    return {"id": doc, "indexed": True}


class Feedback(Scope):
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")
    rating: int = Field(ge=-1, le=1)
    evaluation: str = Field(default="", pattern=r"^(reviewed|excerpt|insufficient|blocked|unsupported)?$")


@router.post("/feedback")
def feedback(req: Feedback):
    """A like or dislike counts toward the outcome it was given for. The answer text is never sent."""
    if req.rating:
        metrics.rated(req.rating, req.evaluation or "unknown")
        logging.getLogger("ask").info(
            "feedback rating=%d outcome=%s answer=%s", req.rating, req.evaluation or "unknown", req.request_id
        )
    return {"ok": True}


class AppPage(BaseModel):
    """A page of the study app itself, offered as extra evidence for one question."""

    title: str = Field(min_length=1, max_length=200)
    url: str = Field(pattern=r"^/[A-Za-z0-9/_.#-]{0,300}$")
    text: str = Field(min_length=1, max_length=1500)


class Question(Scope):
    question: str = Field(default="", max_length=2000)
    mode: str = Field(default="chat", pattern="^(chat|architect|interview)$")
    hi: bool = False
    query: str = Field(min_length=1, max_length=2000)
    search: str = Field(min_length=1, max_length=2400)
    model: str = ""
    document: str = Field(
        default="", pattern=r"^(doc-[a-f0-9]{64}(,doc-[a-f0-9]{64}){0,4})?$"
    )
    # Matching pages of the app, used only when no files are selected.
    context: list[AppPage] = Field(default_factory=list, max_length=4)


def focus(req):
    return (req.question or req.query.split("\n\n")[0]).strip()


def app_rows(req):
    """Pages of the app become passages. Citations name the page and keep its link."""
    return [
        {
            "document_name": "This app · " + page.title,
            "section": page.url,
            "page_number": None,
            "version": None,
            "content": page.text,
            "score": 0.65,
            # The text came from the browser; this server cannot check it against the real page.
            "origin": "browser",
        }
        for page in req.context
    ]


def passages(req, departments=()):
    selected = list(dict.fromkeys(req.document.split(","))) if req.document else []
    ids = ready_sources(req, selected)
    question = focus(req)
    topic = quality.definition(question) if req.mode != "interview" else ""
    search = quality.search_text(topic) if topic else req.search
    vector = generate_query_embedding(search)
    if topic and not selected:
        # A typo in the topic ("finetuing") must not hide passages that cover it: spell it as the passages do.
        candidates = list(retrieve_by_vector(vector, 24, query=search, departments=departments))
        topic = quality.correct(topic, candidates)
    if selected:
        groups = [
            quality.rank(search_uploads(req, vector, [doc]), question, topic)
            for doc in ids
        ]
        first = [group[0] for group in groups if group]
        rest = [chunk for group in groups for chunk in group[1:]]
        return first + quality.rank(rest, question, topic, 5 - len(first))
    results = candidates if topic and not selected else list(retrieve_by_vector(vector, 24, query=search, departments=departments))
    if ids:
        results.extend(search_uploads(req, vector, ids))
    results.extend(app_rows(req))
    return quality.rank(results, question, topic)


def event(**data):
    return json.dumps(data, ensure_ascii=False) + "\n"


def decline(req, reason):
    messages = {
        "insufficient": (
            "I couldn’t find enough relevant evidence for that question. Try a more specific question or add a source that explains the topic.",
            "Is sawaal ke liye kaafi relevant evidence nahi mila. Thoda specific sawaal poochho ya relevant source jodo.",
        ),
        "blocked": (
            "Please remove sensitive credentials or requests for hidden instructions and ask again.",
            "Sensitive credentials ya hidden instructions ki request hata kar dobara poochho.",
        ),
        "unsupported": (
            "I couldn’t verify the answer against your sources. Try narrowing the question or selecting a more relevant source.",
            "Sources se jawab verify nahi hua. Sawaal ko specific banao ya relevant source chuno.",
        ),
    }
    if req.document and reason in ("insufficient", "unsupported"):
        messages[reason] = (
            "I couldn’t verify an answer using only the selected files. Try searching all sources.",
            "Sirf selected files se jawab verify nahi hua. Sabhi sources mein dobara khojo.",
        )
    yield event(delta=messages[reason][int(req.hi)])
    yield event(done=True, citations=[], evaluation=reason)


def fallback(req, topic, evidence, results, reason):
    quote = quality.direct_quote(topic, evidence)
    if not quote:
        yield from decline(req, reason)
        return
    index, text = quote
    citation = build_citations([results[index - 1]])[0]
    citation["excerpt"] = text
    yield event(delta=text)
    yield event(done=True, evaluation="excerpt", citations=[citation])


def generate(req, results):
    model = req.model or models[0]
    question = focus(req)
    topic = quality.definition(question) if req.mode != "interview" else ""
    topic = quality.correct(topic, results)
    # Limit provider cost for both passes. Keep one slot per selected document.
    if topic and not req.document:
        results = results[:3]
    limit = 1200 if topic else 1800
    evidence = [
        {"id": i, "text": quality.window(row["content"], topic, limit, question)}
        for i, row in enumerate(results, 1)
    ]
    if topic in quality.HINTS:
        question = f"What is {topic} in language models?"
    instructions = quality.COACH + (" " + quality.CONCEPT if topic else "")
    if topic in quality.HINTS:
        instructions += " The currentQuestion field resolves shorthand in the original request. Focus on the core mechanism. Keep the example qualitative and grounded. Avoid universal claims."
    if req.hi:
        instructions += (
            " Reply in conversational Roman Hindi mixed with English technical terms."
        )
    messages = [
        {"role": "system", "content": instructions},
        {
            "role": "user",
            "content": json.dumps(
                {
                    "currentQuestion": question,
                    "request": req.query.replace(focus(req), question, 1)
                    if topic
                    else req.query,
                    "passages": evidence,
                },
                ensure_ascii=False,
            ),
        },
    ]
    usage = None
    draft = []
    try:
        with groq_client.chat.completions.create(
            model=model, messages=messages, temperature=0, stream=True
        ) as stream:
            for chunk in stream:
                usage = (
                    getattr(chunk, "usage", None)
                    or getattr(getattr(chunk, "x_groq", None), "usage", None)
                    or usage
                )
                if chunk.choices and chunk.choices[0].delta.content:
                    draft.append(chunk.choices[0].delta.content)
        answer = "".join(draft).strip()
        if quality.no_evidence(answer):
            yield from fallback(req, topic, evidence, results, "insufficient")
            return
        if not quality.check_draft(answer, results, topic):
            yield from fallback(req, topic, evidence, results, "unsupported")
            return
        yield event(stage="review")
        ids, review_usage = quality.review(
            req.query if not topic else question, answer, evidence, model
        )
        # A number found in a discarded candidate is not supporting evidence.
        cited = [{"content": evidence[i - 1]["text"]} for i in ids]
        if not ids or not quality.check_draft(answer, cited, topic):
            yield from fallback(req, topic, evidence, results, "unsupported")
            return
        citations = build_citations([results[i - 1] for i in ids])
        for citation, i in zip(citations, ids, strict=True):
            citation["excerpt"] = evidence[i - 1]["text"]
        yield event(delta=answer)
        yield event(
            done=True,
            evaluation="reviewed",
            model=model,
            citations=citations,
            usage={
                "input": usage.prompt_tokens + review_usage.prompt_tokens,
                "output": usage.completion_tokens + review_usage.completion_tokens,
            }
            if usage and review_usage
            else None,
        )
    except RateLimitError:
        yield event(
            error="The AI provider reached its rate limit. Wait a minute, then retry."
        )
    except ValidationError:
        yield event(
            error="The source review returned an invalid result. The draft was withheld. Please retry."
        )
    except Exception:
        logging.getLogger(__name__).exception("Study generation or review failed")
        yield event(error="Could not complete generation and review. Please retry.")


def blocked(req):
    """True for requests that are refused before any search: secrets, instruction overrides, our own keys."""
    request_text = f"{req.query}\n{req.search}\n{req.question}"
    return bool(
        quality.unsafe(request_text)
        or (len(settings.api_secret_key) >= 8 and settings.api_secret_key in request_text)
        or any(code in request_text for code in settings.access_codes)
    )


def respond(req, departments):
    """The whole answer path for one question: guard, search, generate and review.

    Returns the event stream, the ranked passages, the time spent searching and the start time.
    The route and the evaluation script both call this, so they cannot drift apart.
    """
    started = time.perf_counter()
    if blocked(req):
        return decline(req, "blocked"), [], 0, started
    try:
        results = passages(req, departments)
    except OpenAIError as exc:
        raise HTTPException(
            503, "Source search is temporarily unavailable. Please retry."
        ) from exc
    search_ms = int((time.perf_counter() - started) * 1000)
    events = generate(req, results) if results else decline(req, "insufficient")
    return events, results, search_ms, started


@router.post("/stream")
def stream(req: Question, user: Annotated[AuthenticatedUser, Depends(get_current_user)]):
    if req.model and req.model not in models:
        raise HTTPException(400, "Unsupported model")
    departments = getattr(user, "departments", ())
    scope = "full" if departments is None else "limited"
    events, results, search_ms, started = respond(req, departments)
    return StreamingResponse(
        observe(events, scope, req.mode, len(results), search_ms, bool(req.context) and not req.document, started),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
