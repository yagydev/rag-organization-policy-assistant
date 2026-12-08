from typing import Any


def rerank_results(
    query: str,
    results: list[dict[str, Any]],
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """
    V1 baseline reranker: sort by search score and return top_k.
    Replace with a cross-encoder reranker for semantic reranking.
    """

    if not isinstance(query, str):
        raise TypeError("query must be a string")

    query = query.strip()

    if not query:
        raise ValueError("query cannot be empty or whitespace")

    if not isinstance(results, list):
        raise TypeError("results must be a list")

    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    ranked_results = sorted(
        results,
        key=lambda result: result.get("score") or 0.0,
        reverse=True,
    )

    return ranked_results[:top_k]
