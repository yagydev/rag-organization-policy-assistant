from typing import Any

from backend.app.services.retrieval import retrieve
from backend.app.rag.reranker import rerank_results
from backend.app.rag.context_builder import build_context


def retrieve_context(
    query: str,
    top_k: int = 5,
    retrieval_k: int = 20,
    departments=(),
) -> dict[str, Any]:
    """
    Full retrieval pipeline:
    1. Permission-filtered vector and keyword search (retrieval_k candidates)
    2. Keep the fused ranking
    3. Build context string from top_k results
    """

    if not query.strip():
        raise ValueError("query cannot be empty")

    candidates = retrieve(query=query, top_k=retrieval_k, departments=departments)
    ranked = rerank_results(results=candidates, top_k=top_k)
    context = build_context(ranked)

    return {
        "query": query.strip(),
        "results": ranked,
        "context": context,
    }
