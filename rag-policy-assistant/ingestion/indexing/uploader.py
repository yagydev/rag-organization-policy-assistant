import logging
import os
from pathlib import Path

from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchClient
from dotenv import load_dotenv

from ingestion.processing.pdf_loader import load_pdf, extract_text_from_pdf
from ingestion.processing.text_cleaner import clean_text
from ingestion.chunking.policy_chunker import create_chunks
from ingestion.embeddings.embedder import generate_embeddings_for_chunks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

load_dotenv(dotenv_path=Path.cwd() / ".env")

AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT")
AZURE_SEARCH_INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME")

if not AZURE_SEARCH_ENDPOINT:
    raise ValueError("AZURE_SEARCH_ENDPOINT is not set")

if not AZURE_SEARCH_INDEX_NAME:
    raise ValueError("AZURE_SEARCH_INDEX_NAME is not set")

credential = DefaultAzureCredential()

search_client = SearchClient(
    endpoint=AZURE_SEARCH_ENDPOINT,
    index_name=AZURE_SEARCH_INDEX_NAME,
    credential=credential,
)


def upload_documents(documents: list[dict]) -> None:
    if not documents:
        raise ValueError("documents cannot be empty")

    result = search_client.upload_documents(documents)

    failed_documents = [item for item in result if not item.succeeded]

    if failed_documents:
        raise RuntimeError(f"Failed to upload {len(failed_documents)} documents")

    logger.info(f"Successfully uploaded {len(documents)} documents")


def prepare_search_documents(
    chunks: list[dict],
    document_id: str,
    document_name: str,
    metadata: dict,
) -> list[dict]:
    documents = []

    for chunk in chunks:
        document = {
            "chunk_id": chunk["chunk_id"],
            "document_id": document_id,
            "document_name": document_name,
            "content": chunk["text"],
            "embedding": chunk["embedding"],
            "page_number": chunk["page_number"],
            "section": chunk["section"],
            "department": metadata["department"],
            "policy_type": metadata["policy_type"],
            "version": metadata["version"],
            "effective_date": metadata["effective_date"],
            "expiration_date": metadata["expiration_date"],
            "is_current": metadata["is_current"],
            "access_level": metadata["access_level"],
        }

        documents.append(document)

    return documents


def validate_search_documents(documents: list[dict]) -> None:
    if not documents:
        raise ValueError("No search documents to validate")

    required_fields = [
        "chunk_id", "document_id", "document_name", "content",
        "embedding", "page_number", "section", "department",
        "policy_type", "version", "effective_date",
        "expiration_date", "is_current", "access_level",
    ]

    for document in documents:
        for field in required_fields:
            if field not in document:
                raise ValueError(f"Missing required field: {field}")

        if len(document["embedding"]) != 3072:
            raise ValueError(
                f"Invalid embedding dimensions for "
                f"{document['chunk_id']}: "
                f"{len(document['embedding'])}"
            )

    logger.info(f"Validated {len(documents)} search documents")


def ingest_pdf(
    pdf_path: Path,
    document_id: str,
    metadata: dict,
) -> None:
    reader = load_pdf(pdf_path)
    pages = extract_text_from_pdf(reader)

    cleaned_pages = [
        {"page_number": page["page_number"], "text": clean_text(page["text"])}
        for page in pages
    ]

    chunks = create_chunks(cleaned_pages)

    if not chunks:
        raise ValueError("No chunks were created")

    embedded_chunks = generate_embeddings_for_chunks(chunks, batch_size=10)

    documents = prepare_search_documents(
        embedded_chunks,
        document_id=document_id,
        document_name=pdf_path.name,
        metadata=metadata,
    )

    validate_search_documents(documents)
    upload_documents(documents)

    logger.info(f"Pages processed: {len(cleaned_pages)}")
    logger.info(f"Chunks created: {len(chunks)}")
    logger.info(f"Documents uploaded: {len(documents)}")


if __name__ == "__main__":
    pdf_path = Path(
        "data/raw/HR-POL-001_EMPLOYEE_CODE_OF_CONDUCT_WORKPLACE_ETHICS_POLICY.pdf"
    )

    metadata = {
        "department": "Human Resources",
        "policy_type": "Code of Conduct & Workplace Ethics",
        "version": "2.0",
        "effective_date": "2026-10-01T00:00:00Z",
        "expiration_date": None,
        "is_current": True,
        "access_level": "Internal Use",
    }

    logger.info("Uploader started")
    ingest_pdf(pdf_path, document_id="HR-POL-001", metadata=metadata)
