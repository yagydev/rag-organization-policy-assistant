from typing import Any


def build_citations(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "document_name": r.get("document_name"),
            "section": r.get("section"),
            "page_number": r.get("page_number"),
            "version": r.get("version"),
            # set only for text the server could not check itself (pages sent by the browser)
            **({"origin": r["origin"]} if r.get("origin") else {}),
        }
        for r in results
    ]
