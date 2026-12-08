from typing import Any


def normalize_search_result(result: Any) -> dict:
    return {
        "chunk_id": result.get("chunk_id"),
        "document_id": result.get("document_id"),
        "document_name": result.get("document_name"),
        "content": result.get("content"),
        "page_number": result.get("page_number"),
        "section": result.get("section"),
        "department": result.get("department"),
        "policy_type": result.get("policy_type"),
        "country": result.get("country"),
        "employee_type": result.get("employee_type"),
        "version": result.get("version"),
        "effective_date": result.get("effective_date"),
        "expiration_date": result.get("expiration_date"),
        "is_current": result.get("is_current"),
        "access_level": result.get("access_level"),
        "score": result.get("@search.score"),
    }


def normalize_search_results(results: list[Any]) -> list[dict]:
    return [normalize_search_result(result) for result in results]
