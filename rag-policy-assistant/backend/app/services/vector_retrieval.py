from azure.search.documents.models import VectorizedQuery

from backend.app.services.search_client import search_client

_FIELDS = [
    "chunk_id",
    "document_id",
    "document_name",
    "content",
    "page_number",
    "section",
    "department",
    "policy_type",
    "country",
    "employee_type",
    "version",
    "effective_date",
    "expiration_date",
    "is_current",
    "access_level",
]


def vector_retrieval(query_embedding: list[float], top_k: int = 5) -> list[dict]:
    if not query_embedding:
        raise ValueError("query_embedding cannot be empty")

    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    vector_query = VectorizedQuery(
        vector=query_embedding,
        k_nearest_neighbors=top_k,
        fields="embedding",
    )

    results = search_client.search(
        search_text=None,
        vector_queries=[vector_query],
        top=top_k,
        select=_FIELDS,
    )

    return list(results)
