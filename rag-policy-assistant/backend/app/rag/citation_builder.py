from typing import Any


def build_citations(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Build citations from retrieved policy metadata.
    Citations come from trusted search metadata, not the language model.
    """

    if not isinstance(results, list):
        raise TypeError("results must be a list")

    citations = []

    for result in results:
        citation = {
            "document_name": result.get("document_name"),
            "section": result.get("section"),
            "page_number": result.get("page_number"),
            "version": result.get("version"),
        }

        citations.append(citation)

    return citations
