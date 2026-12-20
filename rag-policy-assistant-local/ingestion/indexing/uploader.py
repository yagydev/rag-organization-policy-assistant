import logging
import os
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from ingestion.processing.file_loader import load_file, SUPPORTED_EXTENSIONS
from ingestion.processing.text_cleaner import clean_text
from ingestion.chunking.policy_chunker import create_chunks
from ingestion.embeddings.embedder import generate_embeddings_for_chunks

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

load_dotenv(dotenv_path=Path.cwd() / ".env")

CHROMA_PERSIST_PATH = os.getenv("CHROMA_PERSIST_PATH", "./chroma_db")
CHROMA_COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "policy_chunks")


def get_collection():
    client = chromadb.PersistentClient(path=CHROMA_PERSIST_PATH)
    return client.get_or_create_collection(
        name=CHROMA_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def ingest_file(file_path: Path, document_id: str, metadata: dict) -> None:
    pages = load_file(file_path)

    cleaned_pages = [
        {"page_number": p["page_number"], "text": clean_text(p["text"])}
        for p in pages
    ]

    chunks = create_chunks(cleaned_pages)

    if not chunks:
        raise ValueError("No chunks were created from the file")

    logger.info(f"Created {len(chunks)} chunks")

    embedded_chunks = generate_embeddings_for_chunks(chunks, batch_size=50)

    logger.info(f"Generated embeddings for {len(embedded_chunks)} chunks")

    collection = get_collection()

    ids = [f"{file_path.name}::{chunk['chunk_id']}" for chunk in embedded_chunks]
    embeddings = [chunk["embedding"] for chunk in embedded_chunks]
    documents = [chunk["text"] for chunk in embedded_chunks]
    metadatas = [
        {
            "chunk_id": chunk["chunk_id"],
            "document_id": document_id,
            "document_name": file_path.name,
            "page_number": chunk["page_number"],
            "section": chunk["section"],
            "department": metadata.get("department", ""),
            "policy_type": metadata.get("policy_type", ""),
            "version": metadata.get("version", ""),
            "effective_date": metadata.get("effective_date", ""),
            "is_current": str(metadata.get("is_current", True)),
            "access_level": metadata.get("access_level", "Internal Use"),
        }
        for chunk in embedded_chunks
    ]

    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas,
    )

    logger.info(f"Uploaded {len(embedded_chunks)} chunks to ChromaDB '{CHROMA_COLLECTION_NAME}'")


def ingest_all_files(data_dir: Path) -> None:
    files = [f for f in data_dir.iterdir() if f.suffix.lower() in SUPPORTED_EXTENSIONS]

    if not files:
        logger.warning(f"No supported files found in {data_dir}. Supported: {SUPPORTED_EXTENSIONS}")
        return

    logger.info(f"Found {len(files)} file(s) to ingest")

    for i, file_path in enumerate(files, 1):
        doc_id = f"DOC-{i:03d}"
        logger.info(f"Ingesting [{i}/{len(files)}]: {file_path.name}")
        try:
            ingest_file(
                file_path,
                document_id=doc_id,
                metadata={
                    "department": "General",
                    "policy_type": "Reference Document",
                    "version": "1.0",
                    "effective_date": "2026-01-01",
                    "is_current": True,
                    "access_level": "Internal Use",
                },
            )
        except Exception as e:
            logger.error(f"Failed to ingest {file_path.name}: {e}")


if __name__ == "__main__":
    data_dir = Path("data/raw")
    logger.info(f"Starting ingestion — supported types: {SUPPORTED_EXTENSIONS}")
    ingest_all_files(data_dir)
    logger.info("Done.")
