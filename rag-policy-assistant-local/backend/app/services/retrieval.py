from backend.app.services.chroma_client import get_collection
from backend.app.services.openai_client import generate_query_embedding


def retrieve(
    query: str,
    top_k: int = 5,
) -> list[dict]:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")

    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    query_embedding = generate_query_embedding(query)

    return retrieve_by_vector(query_embedding, top_k)


def retrieve_by_vector(query_embedding: list[float], top_k: int = 5) -> list[dict]:
    collection = get_collection()

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        # chunks still being published (or being replaced) are hidden
        where={"is_current": "True"},
        include=["documents", "metadatas", "distances"],
    )

    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]

    normalized = []

    for content, metadata, distance in zip(documents, metadatas, distances):
        normalized.append(
            {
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
                "score": 1 - distance,  # cosine similarity
            }
        )

    return normalized
