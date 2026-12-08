from backend.app.services.query_processor import process_query


def prepare_query(raw_query: str) -> str:
    return process_query(raw_query)
