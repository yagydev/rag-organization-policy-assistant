import logging
import os
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from ingestion.processing.pdf_loader import load_pdf, extract_text_from_pdf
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


def ingest_pdf(
    pdf_path: Path,
    document_id: str,
    metadata: dict,
) -> None:
    reader = load_pdf(pdf_path)
    pages = extract_text_from_pdf(reader)

    cleaned_pages = [
        {"page_number": p["page_number"], "text": clean_text(p["text"])}
        for p in pages
    ]

    chunks = create_chunks(cleaned_pages)

    if not chunks:
        raise ValueError("No chunks were created from the PDF")

    logger.info(f"Created {len(chunks)} chunks")

    embedded_chunks = generate_embeddings_for_chunks(chunks, batch_size=50)

    logger.info(f"Generated embeddings for {len(embedded_chunks)} chunks")

    collection = get_collection()

    ids = [chunk["chunk_id"] for chunk in embedded_chunks]
    embeddings = [chunk["embedding"] for chunk in embedded_chunks]
    documents = [chunk["text"] for chunk in embedded_chunks]
    metadatas = [
        {
            "chunk_id": chunk["chunk_id"],
            "document_id": document_id,
            "document_name": pdf_path.name,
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

    logger.info(f"Uploaded {len(embedded_chunks)} chunks to ChromaDB collection '{CHROMA_COLLECTION_NAME}'")


if __name__ == "__main__":
    pdf_path = Path(
        "data/raw/HR-POL-001_EMPLOYEE_CODE_OF_CONDUCT_WORKPLACE_ETHICS_POLICY.pdf"
    )

    metadata = {
        "department": "Human Resources",
        "policy_type": "Code of Conduct & Workplace Ethics",
        "version": "2.0",
        "effective_date": "2026-10-01",
        "is_current": True,
        "access_level": "Internal Use",
    }

    logger.info("Starting ingestion...")
    ingest_pdf(pdf_path, document_id="HR-POL-001", metadata=metadata)
    logger.info("Done.")
