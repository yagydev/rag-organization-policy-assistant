from typing import Any


def build_context(results: list[dict[str, Any]]) -> str:
    if not isinstance(results, list):
        raise TypeError("results must be a list")

    if not results:
        return ""

    context_parts = []

    for index, result in enumerate(results, start=1):
        context_parts.append(
            f"""Source {index}
Document: {result.get("document_name")}
Section: {result.get("section")}
Page: {result.get("page_number")}
Department: {result.get("department")}
Policy Type: {result.get("policy_type")}
Version: {result.get("version")}
Effective Date: {result.get("effective_date")}
Content:
{result.get("content")}

"""
        )

    return "\n".join(context_parts)
