import threading

import chromadb
from chromadb import Collection
from chromadb.api.client import SharedSystemClient

from backend.app.core.config import settings
from ingestion.indexing import active

_client = chromadb.PersistentClient(path=settings.chroma_persist_path)


_stamp = active.stamp(settings.chroma_persist_path, settings.chroma_collection_name)
_reload = threading.Lock()


def get_collection(name: str | None = None) -> Collection:
    global _client, _stamp
    with _reload:
        stamp = active.stamp(settings.chroma_persist_path, settings.chroma_collection_name)
        if stamp != _stamp:
            # another process published: reopen, or vector search keeps serving what it had loaded
            SharedSystemClient.clear_system_cache()
            _client = chromadb.PersistentClient(path=settings.chroma_persist_path)
            _stamp = stamp
    name = name or active.read(settings.chroma_persist_path, settings.chroma_collection_name)["active"]
    return _client.get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def get_upload_collection(workspace: str) -> Collection:
    """Only pass the server-derived digest, never a filename or a raw browser key."""
    return _client.get_or_create_collection(
        name=f"ask-{workspace}", metadata={"hnsw:space": "cosine"}
    )
