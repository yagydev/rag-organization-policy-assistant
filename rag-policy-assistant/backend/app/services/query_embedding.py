from backend.app.services.openai_client import openai_client
from backend.app.core.config import settings


def generate_query_embedding(query: str) -> list[float]:
    if not isinstance(query, str):
        raise TypeError("query must be a string")

    query = query.strip()

    if not query:
        raise ValueError("query cannot be empty or whitespace")

    response = openai_client.embeddings.create(
        model=settings.azure_openai_embedding_deployment,
        input=query,
    )

    embedding = response.data[0].embedding

    if not embedding:
        raise ValueError("embedding generation returned an empty vector")

    return embedding
