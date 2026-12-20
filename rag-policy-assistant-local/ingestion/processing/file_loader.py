import logging
from pathlib import Path

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


def load_file(file_path: Path) -> list[dict]:
    """Load any supported file and return list of {page_number, text} dicts."""
    ext = file_path.suffix.lower()

    if ext == ".pdf":
        return _load_pdf(file_path)
    elif ext == ".docx":
        return _load_docx(file_path)
    elif ext in (".txt", ".md"):
        return _load_text(file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}. Supported: {SUPPORTED_EXTENSIONS}")


def _load_pdf(file_path: Path) -> list[dict]:
    from pypdf import PdfReader
    reader = PdfReader(str(file_path))
    pages = []
    for i, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append({"page_number": i, "text": text})
    return pages


def _load_docx(file_path: Path) -> list[dict]:
    from docx import Document
    doc = Document(str(file_path))
    # Treat every 30 paragraphs as one "page"
    all_paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    chunk_size = 30
    pages = []
    for i in range(0, len(all_paragraphs), chunk_size):
        text = "\n".join(all_paragraphs[i:i + chunk_size])
        pages.append({"page_number": (i // chunk_size) + 1, "text": text})
    return pages or [{"page_number": 1, "text": ""}]


def _load_text(file_path: Path) -> list[dict]:
    text = file_path.read_text(encoding="utf-8", errors="ignore")
    # Split into ~3000 char pages
    page_size = 3000
    pages = []
    for i in range(0, len(text), page_size):
        pages.append({"page_number": (i // page_size) + 1, "text": text[i:i + page_size]})
    return pages or [{"page_number": 1, "text": ""}]
