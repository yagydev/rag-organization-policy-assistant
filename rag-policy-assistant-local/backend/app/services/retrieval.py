import math

from backend.app.core.config import settings
from backend.app.services import keyword
from backend.app.services.chroma_client import get_collection
from backend.app.services.openai_client import generate_query_embedding
from ingestion.indexing import active

# departments: None reads everything; otherwise only these plus the shared one
SHARED = "General"


def _visible(departments) -> dict:
    published = {"is_current": "True"}
    if departments is None:
        return published
    return {"$and": [published, {"department": {"$in": sorted({SHARED, *departments})}}]}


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


def retrieve_by_vector(
    query_embedding: list[float], top_k: int = 5, query: str = "", departments=()
) -> list[dict]:
    """Vector search, merged with keyword search when the query text is given.

    Without departments only shared documents are returned.
    """
    collection = get_collection()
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
