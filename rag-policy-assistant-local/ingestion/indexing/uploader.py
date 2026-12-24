import logging
import os
import sys
from hashlib import sha256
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


def document_id_for(path: Path) -> str:
    """Stable across runs: adding or removing other files never renumbers a document."""
    return "DOC-" + sha256(path.name.encode()).hexdigest()[:20]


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

    if len(embedded_chunks) != len(chunks):
        raise ValueError("Incomplete embedding response")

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

    # Write the new chunks before removing old ones, so a failed write never loses the document.
    previous = collection.get(where={"document_name": file_path.name}, include=[])["ids"]
    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas,
    )
    stale = sorted(set(previous).difference(ids))
    if stale:
        collection.delete(ids=stale)

    logger.info(f"Uploaded {len(embedded_chunks)} chunks to ChromaDB '{CHROMA_COLLECTION_NAME}'")


def source_files(data_dir: Path) -> list[Path]:
    return sorted(f for f in data_dir.iterdir() if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS)


def remove_deleted_files(data_dir: Path, apply: bool = False) -> list[str]:
    """List indexed documents whose file is gone; delete their chunks only when apply is True."""
    present = {f.name for f in source_files(data_dir)}
    if not present:
        raise ValueError(f"No source files in {data_dir}; refusing to treat every document as deleted")
    collection = get_collection()
    records = collection.get(include=["metadatas"])
    gone: dict[str, list[str]] = {}
    for chunk_id, meta in zip(records["ids"], records["metadatas"]):
        name = (meta or {}).get("document_name")
        if name and name not in present:
            gone.setdefault(name, []).append(chunk_id)
    for name, ids in sorted(gone.items()):
        logger.info("%s: %s (%d chunks)", "Removing" if apply else "Deleted file still indexed", name, len(ids))
        if apply:
            collection.delete(ids=ids)
    return sorted(gone)


def ingest_all_files(data_dir: Path) -> None:
    files = source_files(data_dir)

    if not files:
        logger.warning(f"No supported files found in {data_dir}. Supported: {SUPPORTED_EXTENSIONS}")
        return

    logger.info(f"Found {len(files)} file(s) to ingest")

    failed = []
    for i, file_path in enumerate(files, 1):
        logger.info(f"Ingesting [{i}/{len(files)}]: {file_path.name}")
        try:
            ingest_file(
                file_path,
                document_id=document_id_for(file_path),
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
            failed.append(file_path.name)
            logger.error(f"Failed to ingest {file_path.name}: {e}")

    if failed:
        raise RuntimeError(f"{len(failed)} of {len(files)} files failed: {', '.join(failed)}")


if __name__ == "__main__":
    data_dir = Path("data/raw")
    if sys.argv[1:] not in ([], ["--prune-preview"], ["--prune"]):
        sys.exit("Usage: python -m ingestion.indexing.uploader [--prune-preview | --prune]")
    if sys.argv[1:]:
        # only looks at what is indexed; nothing is embedded
        gone = remove_deleted_files(data_dir, apply=sys.argv[1] == "--prune")
        logger.info("%d deleted file(s) %s", len(gone), "removed" if sys.argv[1] == "--prune" else "found")
    else:
        logger.info(f"Starting ingestion — supported types: {SUPPORTED_EXTENSIONS}")
        ingest_all_files(data_dir)
        stale = remove_deleted_files(data_dir) if source_files(data_dir) else []
        if stale:
            logger.warning("Run with --prune to remove %d deleted file(s) from the index", len(stale))
        logger.info("Done.")
