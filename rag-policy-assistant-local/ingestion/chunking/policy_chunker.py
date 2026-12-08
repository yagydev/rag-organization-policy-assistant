import re
from typing import Any

CHUNK_SIZE = 600
CHUNK_OVERLAP = 80

SECTION_PATTERN = re.compile(r"^\d+\.\s+.+$")


def is_section_heading(line: str) -> bool:
    return bool(SECTION_PATTERN.match(line.strip()))


def split_into_sections(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sections = []
    current_section = None
    current_page = None
    current_text = []

    for page in pages:
        for line in page["text"].splitlines():
            line = line.strip()
            if not line:
                continue

            if is_section_heading(line):
                if current_text:
                    sections.append({
                        "section": current_section or "DOCUMENT_METADATA",
                        "page_number": current_page,
                        "text": "\n".join(current_text).strip(),
                    })
                current_section = line
                current_page = page["page_number"]
                current_text = []
            else:
                if current_section is None and not current_text:
                    current_page = page["page_number"]
                current_text.append(line)

    if current_text:
        sections.append({
            "section": current_section or "DOCUMENT_METADATA",
            "page_number": current_page,
            "text": "\n".join(current_text).strip(),
        })

    return sections


def split_text_into_chunks(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    tokens = text.split()
    if not tokens:
        return []
    if len(tokens) <= chunk_size:
        return [text.strip()]

    chunks = []
    start = 0
    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        chunks.append(" ".join(tokens[start:end]).strip())
        if end >= len(tokens):
            break
        start = end - chunk_overlap
    return chunks


def create_chunks(
    pages: list[dict[str, Any]],
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[dict[str, Any]]:
    sections = split_into_sections(pages)
    chunks = []
    counter = 1

    for section in sections:
        for idx, text in enumerate(split_text_into_chunks(section["text"], chunk_size, chunk_overlap)):
            chunks.append({
                "chunk_id": f"chunk_{counter:04d}",
                "chunk_index": idx,
                "section": section["section"],
                "page_number": section["page_number"],
                "text": text,
            })
            counter += 1

    return chunks
