from pathlib import Path


def extract_filename_metadata(pdf_path: str | Path) -> dict:
    """
    Extract basic metadata from a PDF filename.
    Override with richer metadata for production ingestion.
    """
    name = Path(pdf_path).stem

    return {
        "document_id": name,
        "document_name": Path(pdf_path).name,
    }
