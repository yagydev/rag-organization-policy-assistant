import logging
import time

from openai import OpenAI

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

openai_client = OpenAI(api_key=settings.openai_api_key)


def generate_query_embedding(query: str, model: str | None = None) -> list[float]:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")

    response = openai_client.embeddings.create(
        model=model or settings.openai_embedding_model,
        input=query.strip(),
    )

    return response.data[0].embedding
