import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(dotenv_path=Path.cwd() / ".env")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")

if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY is not set")

client = OpenAI(api_key=OPENAI_API_KEY)


def generate_embeddings_for_chunks(
    chunks: list[dict],
    batch_size: int = 50,
) -> list[dict]:
    if not chunks:
        return []

    embedded_chunks = []

    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        texts = [chunk["text"] for chunk in batch]

        response = client.embeddings.create(
            model=OPENAI_EMBEDDING_MODEL,
            input=texts,
        )

        for chunk, embedding_obj in zip(batch, response.data):
            embedded = chunk.copy()
            embedded["embedding"] = embedding_obj.embedding
            embedded_chunks.append(embedded)

    return embedded_chunks
