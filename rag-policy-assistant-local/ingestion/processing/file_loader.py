import logging
from pathlib import Path

from ingestion.processing.ocr import ocr
from ingestion.processing.tabular import LOADERS

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"} | IMAGE_EXTENSIONS | set(LOADERS)


def load_file(file_path: Path) -> list[dict]:
    """Load any supported file and return list of {page_number, text} dicts."""
    ext = file_path.suffix.lower()

    if ext == ".pdf":
        return _load_pdf(file_path)
    elif ext == ".docx":
        return _load_docx(file_path)
    elif ext in (".txt", ".md"):
        return _load_text(file_path)
    elif ext in IMAGE_EXTENSIONS:
        return ocr(file_path)
    elif ext in LOADERS:
        return LOADERS[ext](file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}. Supported: {SUPPORTED_EXTENSIONS}")


def _load_pdf(file_path: Path) -> list[dict]:
    from pypdf import PdfReader
    reader = PdfReader(str(file_path))
    pages, scanned = [], []
    for i, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append({"page_number": i, "text": text})
        else:
            scanned.append(i)
    if scanned:
        pages = sorted(pages + ocr(file_path, scanned), key=lambda p: p["page_number"])
    return pages


def _load_docx(file_path: Path) -> list[dict]:
    from docx import Document
    doc = Document(str(file_path))
    # Paragraphs and table rows in the order they appear in the document
    all_paragraphs = []
    for block in doc.iter_inner_content():
        if hasattr(block, "rows"):
            for row in block.rows:
                cells, seen = [], set()
                for cell in row.cells:  # a merged cell is listed once per column it spans
                    if cell._tc not in seen:
                        seen.add(cell._tc)
                        cells.append(cell.text.strip())
                if any(cells):
                    all_paragraphs.append(" | ".join(cells))
        elif block.text.strip():
            all_paragraphs.append(block.text)
    # Treat every 30 lines as one "page"
    chunk_size = 30
    pages = []
    for i in range(0, len(all_paragraphs), chunk_size):
        text = "\n".join(all_paragraphs[i:i + chunk_size])
        pages.append({"page_number": (i // chunk_size) + 1, "text": text})
    return pages or [{"page_number": 1, "text": ""}]


def _load_text(file_path: Path) -> list[dict]:
    text = file_path.read_text(encoding="utf-8", errors="ignore")
    # ~3000 char pages, always cut on a line boundary so code blocks and tables are not torn mid-line
    page_size = 3000
    pages, current, size = [], [], 0
    for line in text.splitlines():
        current.append(line)
        size += len(line) + 1
        if size >= page_size:
            pages.append({"page_number": len(pages) + 1, "text": "\n".join(current)})
            current, size = [], 0
    if current:
        pages.append({"page_number": len(pages) + 1, "text": "\n".join(current)})
    return pages or [{"page_number": 1, "text": ""}]
