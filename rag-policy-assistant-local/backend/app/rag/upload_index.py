"""Private upload retrieval, using the same embedding space as the shared index."""

import json
from contextlib import closing

from fastapi import HTTPException
from openai import OpenAIError

from backend.app.core.config import settings
from backend.app.services.chroma_client import get_upload_collection
from backend.app.services.openai_client import openai_client


def chunks(pages):
    for page, text in enumerate(pages, 1):
        for start in range(0, len(text), 1300):
            part = text[start : start + 1500].strip()
            if part:
                yield page, part
            if start + 1500 >= len(text):
                break


def embed(texts):
    response = openai_client.embeddings.create(
        model=settings.openai_embedding_model, input=texts
    )
    return [row.embedding for row in sorted(response.data, key=lambda row: row.index)]


def index(scope, doc_id, name, pages, *, existing=False):
    # Build embeddings before acquiring the SQLite writer lock. A failed batch
    # must not publish a partial document or replace a previously indexed copy.
    with closing(scope.db()) as db:
        if db.execute(
            "SELECT 1 FROM indexed WHERE id=? AND model=?",
            (doc_id, settings.openai_embedding_model),
        ).fetchone():
            return
    parts = list(chunks(pages))
    vectors = []
    try:
        for start in range(0, len(parts), 32):
            vectors.extend(embed([part for _, part in parts[start : start + 32]]))
    except OpenAIError as exc:
        raise HTTPException(
            503, "Could not embed this source. Check the embedding service and retry."
        ) from exc
    if not parts or len(vectors) != len(parts):
        raise HTTPException(503, "Incomplete embeddings. Please retry.")
    with closing(scope.db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT title FROM items WHERE id=?", (doc_id,)).fetchone()
        if existing and not row:
            raise HTTPException(404, "Source removed during indexing")
        if row:
            name = row[0]
        collection = get_upload_collection(scope.path.stem)
        collection.upsert(
            ids=[f"{doc_id}-{i}" for i in range(len(parts))],
            embeddings=vectors,
            documents=[part for _, part in parts],
            metadatas=[
                {
                    "document_id": doc_id,
                    "document_name": name,
                    "section": f"Passage {i + 1}",
                    "page_number": page if name.lower().endswith(".pdf") else 0,
                }
                for i, (page, _) in enumerate(parts)
            ],
        )
        db.execute(
            "INSERT OR IGNORE INTO items VALUES(?,?,?)",
            (doc_id, name, json.dumps(pages)),
        )
        db.execute(
            "INSERT OR REPLACE INTO indexed VALUES(?,?)",
            (doc_id, settings.openai_embedding_model),
        )


def ready_sources(req, selected):
    if not req.path.exists():
        if selected:
            raise HTTPException(404, "Selected source unavailable")
        return []
    with closing(req.db()) as db:
        rows = dict(
            db.execute(
                "SELECT items.id,indexed.model FROM items LEFT JOIN indexed USING(id) WHERE items.id LIKE 'doc-%'"
            )
        )
        if any(doc not in rows for doc in selected):
            raise HTTPException(404, "Selected source unavailable")
        ids = selected or list(rows)
        for doc in ids:
            if rows[doc] != settings.openai_embedding_model:
                name, body = db.execute(
                    "SELECT title,body FROM items WHERE id=?", (doc,)
                ).fetchone()
                index(req, doc, name, json.loads(body), existing=True)
    return ids


def search_uploads(scope, vector, ids):
    response = get_upload_collection(scope.path.stem).query(
        query_embeddings=[vector],
        where={"document_id": {"$in": ids}},
        n_results=5,
        include=["documents", "metadatas", "distances"],
    )
    return [
        dict(
            meta,
            content=text,
            page_number=meta["page_number"] or None,
            score=1 - distance,
        )
        for text, meta, distance in zip(
            response["documents"][0],
            response["metadatas"][0],
            response["distances"][0],
            strict=True,
        )
    ]
