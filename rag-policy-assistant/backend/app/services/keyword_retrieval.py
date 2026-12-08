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


def keyword_retrieval(query: str, top_k: int = 5) -> list[dict]:
    if not isinstance(query, str):
        raise TypeError("query must be a string")

    query = query.strip()

    if not query:
        raise ValueError("query cannot be empty or whitespace")

    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    results = search_client.search(
        search_text=query,
        top=top_k,
        select=_FIELDS,
    )

    return list(results)
