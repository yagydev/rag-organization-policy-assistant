def process_query(query: str) -> str:
    if not isinstance(query, str):
        raise TypeError("query must be a string")

    processed_query = query.strip()

    if not processed_query:
        raise ValueError("query cannot be empty or whitespace")

    return processed_query
