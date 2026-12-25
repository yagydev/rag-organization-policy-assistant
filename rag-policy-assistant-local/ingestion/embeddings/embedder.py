import os
from pathlib import Path

from dotenv import load_dotenv
from openai import APIConnectionError, APITimeoutError, InternalServerError, OpenAI, RateLimitError

from ingestion.embeddings.resilience import Cache, Pacer, with_retries

load_dotenv(dotenv_path=Path.cwd() / ".env")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
TRANSIENT = (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError)

if not OPENAI_API_KEY:
    raise ValueError("OPENAI_API_KEY is not set")

client = OpenAI(api_key=OPENAI_API_KEY, max_retries=0)  # retries are handled below
pacer = Pacer(int(os.getenv("INGESTION_TOKENS_PER_MINUTE", "0")))


def _cache() -> Cache:
    return Cache(Path(os.getenv("CHROMA_PERSIST_PATH", "./chroma_db")) / "embedding_cache.sqlite")


def generate_embeddings_for_chunks(
    chunks: list[dict],
    batch_size: int = 50,
    model: str | None = None,
) -> list[dict]:
    if not chunks:
        return []

    model = model or OPENAI_EMBEDDING_MODEL
    cache = _cache()
    try:
        keys = [cache.key(model, chunk["text"]) for chunk in chunks]
        vectors = {key: cache.get(key) for key in set(keys)}
        missing = list({key: chunk["text"] for key, chunk in zip(keys, chunks) if vectors[key] is None}.items())

        for start in range(0, len(missing), batch_size):
            batch = missing[start:start + batch_size]
            texts = [text for _, text in batch]
            pacer.wait(texts)
            response = with_retries(lambda: client.embeddings.create(model=model, input=texts), TRANSIENT)
            if len(response.data) != len(batch):
                raise ValueError("Incomplete embedding response")
            done = [(key, row.embedding) for (key, _), row in zip(batch, response.data)]
            cache.put(done)  # checkpoint
            vectors.update(done)
    finally:
        cache.close()

    return [{**chunk, "embedding": vectors[key]} for key, chunk in zip(keys, chunks)]
