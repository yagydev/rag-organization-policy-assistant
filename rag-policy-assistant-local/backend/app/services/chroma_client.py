import chromadb
from chromadb import Collection

from backend.app.core.config import settings

_client = chromadb.PersistentClient(path=settings.chroma_persist_path)


def get_collection() -> Collection:
    return _client.get_or_create_collection(
        name=settings.chroma_collection_name,
        metadata={"hnsw:space": "cosine"},
    )
