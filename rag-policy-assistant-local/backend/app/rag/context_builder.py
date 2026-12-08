from typing import Any


def build_context(results: list[dict[str, Any]]) -> str:
    if not results:
        return ""

    parts = []

    for i, result in enumerate(results, start=1):
        parts.append(
            f"Source {i}\n"
            f"Document: {result.get('document_name')}\n"
            f"Section: {result.get('section')}\n"
            f"Page: {result.get('page_number')}\n"
            f"Department: {result.get('department')}\n"
            f"Policy Type: {result.get('policy_type')}\n"
            f"Version: {result.get('version')}\n"
            f"Content:\n{result.get('content')}\n"
        )

    return "\n".join(parts)
