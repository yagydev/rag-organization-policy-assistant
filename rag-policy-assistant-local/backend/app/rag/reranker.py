from typing import Any


def rerank_results(
    results: list[dict[str, Any]],
    top_k: int = 5,
) -> list[dict[str, Any]]:
    ranked = sorted(results, key=lambda r: r.get("fused") or r.get("score") or 0.0, reverse=True)
    return ranked[:top_k]
