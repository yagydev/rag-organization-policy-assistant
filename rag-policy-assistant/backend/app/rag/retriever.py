from typing import Any

from backend.app.services.hybrid_retrieval import hybrid_retrieval
from backend.app.services.result_normalizer import normalize_search_results
from backend.app.rag.reranker import rerank_results
from backend.app.rag.context_builder import build_context


def retrieve_context(
    query: str,
    top_k: int = 5,
    retrieval_k: int = 20,
    filter_expression: str | None = None,
) -> dict[str, Any]:
    """
    Full retrieval pipeline:
    1. Hybrid retrieval (keyword + vector)
    2. Result normalization
    3. Reranking by score
    4. Context string construction
    """

    if not isinstance(query, str):
        raise TypeError("query must be a string")

    query = query.strip()

    if not query:
        raise ValueError("query cannot be empty or whitespace")

    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    if retrieval_k < top_k:
        raise ValueError("retrieval_k must be greater than or equal to top_k")

    retrieved_results = hybrid_retrieval(
        query=query,
        top_k=retrieval_k,
        filter_expression=filter_expression,
    )

    normalized_results = normalize_search_results(retrieved_results)

    ranked_results = rerank_results(
        query=query,
        results=normalized_results,
        top_k=top_k,
    )

    context = build_context(ranked_results)

    return {
        "query": query,
        "results": ranked_results,
        "context": context,
    }
