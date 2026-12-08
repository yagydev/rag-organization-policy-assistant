import os
from pathlib import Path

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import AzureOpenAI

load_dotenv(dotenv_path=Path.cwd() / ".env")

AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION")

if not AZURE_OPENAI_ENDPOINT:
    raise ValueError("AZURE_OPENAI_ENDPOINT is not set")

if not AZURE_OPENAI_EMBEDDING_DEPLOYMENT:
    raise ValueError("AZURE_OPENAI_EMBEDDING_DEPLOYMENT is not set")

if not AZURE_OPENAI_API_VERSION:
    raise ValueError("AZURE_OPENAI_API_VERSION is not set")

credential = DefaultAzureCredential()

token_provider = get_bearer_token_provider(
    credential,
    "https://cognitiveservices.azure.com/.default",
)

client = AzureOpenAI(
    azure_endpoint=AZURE_OPENAI_ENDPOINT,
    azure_ad_token_provider=token_provider,
    api_version=AZURE_OPENAI_API_VERSION,
)


def generate_embedding(text: str) -> list[float]:
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    text = text.strip()

    if not text:
        raise ValueError("text cannot be empty")

    response = client.embeddings.create(
        model=AZURE_OPENAI_EMBEDDING_DEPLOYMENT,
        input=text,
    )

    return response.data[0].embedding


def generate_embeddings_for_chunks(
    chunks: list[dict],
    batch_size: int = 10,
) -> list[dict]:
    if not chunks:
        return []

    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    embedded_chunks = []

    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        texts = [chunk["text"] for chunk in batch]

        response = client.embeddings.create(
            model=AZURE_OPENAI_EMBEDDING_DEPLOYMENT,
            input=texts,
        )

        embeddings = response.data

        if len(embeddings) != len(batch):
            raise ValueError(
                "Number of embeddings does not match number of chunks"
            )

        for chunk, embedding in zip(batch, embeddings):
            embedded_chunk = chunk.copy()
            embedded_chunk["embedding"] = embedding.embedding
            embedded_chunks.append(embedded_chunk)

    return embedded_chunks
