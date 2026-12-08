from pathlib import Path

from pypdf import PdfReader


def load_pdf(pdf_path: str | Path) -> PdfReader:
    pdf_path = Path(pdf_path)

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a PDF file, got: {pdf_path}")

    return PdfReader(str(pdf_path))


def extract_text_from_pdf(reader: PdfReader) -> list[dict]:
    pages = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""

        pages.append(
            {
                "page_number": page_number,
                "text": text,
            }
        )

    return pages
