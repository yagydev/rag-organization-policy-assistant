from azure.search.documents.models import VectorizedQuery

from backend.app.services.search_client import search_client
from backend.app.services.query_embedding import generate_query_embedding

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


def hybrid_retrieval(
    query: str,
    top_k: int = 5,
    filter_expression: str | None = None,
) -> list[dict]:
    if not isinstance(query, str):
        raise TypeError("query must be a string")

    query = query.strip()

    if not query:
        raise ValueError("query cannot be empty or whitespace")

    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    query_embedding = generate_query_embedding(query)

    vector_query = VectorizedQuery(
        vector=query_embedding,
        k_nearest_neighbors=top_k,
        fields="embedding",
    )

    results = search_client.search(
        search_text=query,
        vector_queries=[vector_query],
        filter=filter_expression,
        top=top_k,
        select=_FIELDS,
    )

    return list(results)
