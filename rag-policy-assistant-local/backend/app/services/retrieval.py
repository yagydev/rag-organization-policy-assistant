import logging
import math

from backend.app.core.config import settings
from backend.app.services import keyword
from backend.app.services.chroma_client import get_collection
from backend.app.services.openai_client import generate_query_embedding
from ingestion.indexing import active

logger = logging.getLogger(__name__)

# departments: None reads everything; otherwise only these plus the shared one
SHARED = "General"
RESTRICTED = "Restricted"  # an access level only the full-access code may read


def _visible(departments) -> dict:
    published = {"is_current": "True"}
    if departments is None:
        return published
    return {"$and": [
        published,
        {"department": {"$in": sorted({SHARED, *departments})}},
        {"access_level": {"$ne": RESTRICTED}},
    ]}


def _cosine(a, b) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    return float(sum(x * y for x, y in zip(a, b)) / norm) if norm else 0.0


def retrieve(
    query: str,
    top_k: int = 5,
    departments=(),
) -> list[dict]:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")

    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    query_embedding = generate_query_embedding(query)

    return retrieve_by_vector(query_embedding, top_k, query=query, departments=departments)


def _pointer() -> dict:
    return active.read(settings.chroma_persist_path, settings.chroma_collection_name)


def _search(collection, model: str | None, query_embedding, top_k, query, departments) -> list[dict]:
    """Search one collection, embedding the question again if it was built with another model."""
    if query and model and model != settings.openai_embedding_model:
        query_embedding = generate_query_embedding(query, model)
    return _search_collection(collection, query_embedding, top_k, query, departments)


def retrieve_by_vector(
    query_embedding: list[float], top_k: int = 5, query: str = "", departments=()
) -> list[dict]:
    """Search the live collection, or the candidate for its canary share of questions.

    Without departments only shared documents are returned.
    """
    pointer = _pointer()
    live, candidate = pointer["active"], pointer["candidate"]
    canary = bool(candidate and query and active.in_canary(query, pointer["canary"]))
    collection = get_collection(candidate) if canary else get_collection()
    rows = _search(collection, pointer["models"].get(candidate if canary else live),
                   query_embedding, top_k, query, departments)
    if candidate and pointer["shadow"] and query and not canary:
        try:
            other = _search(get_collection(candidate), pointer["models"].get(candidate),
                            query_embedding, top_k, query, departments)
            keys = lambda found: {(r["document_id"], r["content"]) for r in found[:5]}
            # counts only: questions and passages are not logged
            logger.info("shadow overlap %d of %d", len(keys(rows) & keys(other)), len(keys(rows)))
        except Exception:
            logger.exception("Shadow search failed")  # never affects the answer
    return rows


def _search_collection(collection, query_embedding, top_k: int, query: str, departments) -> list[dict]:
    """Vector search, merged with keyword search when the query text is given."""
    where = _visible(departments)

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    found = {
        key: (content, metadata, 1 - distance)  # cosine similarity
        for key, content, metadata, distance in zip(
            results["ids"][0], results["documents"][0], results["metadatas"][0], results["distances"][0]
        )
    }
    order = list(found)
    fused: dict[str, float] = {}

    words = keyword.search(
        collection,
        active.registry_path(settings.chroma_persist_path, collection.name, settings.chroma_collection_name),
        query,
        None if departments is None else {SHARED, *departments},
        top_k,
    ) if query else []

    if words:
        extra = [key for key in words if key not in found]
        if extra:
            # the permission filter is applied again here: the keyword index is never the authority
            rows = collection.get(ids=extra, where=where, include=["documents", "metadatas", "embeddings"])
            for key, content, metadata, vector in zip(
                rows["ids"], rows["documents"], rows["metadatas"], rows["embeddings"]
            ):
                found[key] = (content, metadata, _cosine(query_embedding, vector))
        # reciprocal rank fusion: a chunk that ranks well in both lists comes first
        for ranking in (order, words):
            for rank, key in enumerate(ranking, 1):
                if key in found:
                    fused[key] = fused.get(key, 0.0) + 1 / (60 + rank)
        order = sorted(fused, key=fused.get, reverse=True)[:top_k]

    normalized = []

    for key in order:
        content, metadata, score = found[key]
        row = {
            "chunk_id": metadata.get("chunk_id"),
            "document_id": metadata.get("document_id"),
            "document_name": metadata.get("document_name"),
            "content": content,
            "page_number": metadata.get("page_number"),
            "section": metadata.get("section"),
            "department": metadata.get("department"),
            "policy_type": metadata.get("policy_type"),
            "version": metadata.get("version"),
            "effective_date": metadata.get("effective_date"),
            "is_current": metadata.get("is_current"),
            "access_level": metadata.get("access_level"),
            "score": score,
        }
        if key in fused:
            row["fused"] = fused[key]
        normalized.append(row)

    return normalized
