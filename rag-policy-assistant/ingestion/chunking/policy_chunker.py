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
        page_number = page["page_number"]
        text = page["text"]

        for line in text.splitlines():
            line = line.strip()

            if not line:
                continue

            if is_section_heading(line):
                if current_text:
                    sections.append(
                        {
                            "section": (
                                current_section
                                if current_section is not None
                                else "DOCUMENT_METADATA"
                            ),
                            "page_number": current_page,
                            "text": "\n".join(current_text).strip(),
                        }
                    )

                current_section = line
                current_page = page_number
                current_text = []

            else:
                if current_section is None and not current_text:
                    current_page = page_number

                current_text.append(line)

    if current_text:
        sections.append(
            {
                "section": (
                    current_section
                    if current_section is not None
                    else "DOCUMENT_METADATA"
                ),
                "page_number": current_page,
                "text": "\n".join(current_text).strip(),
            }
        )

    return sections


def split_text_into_chunks(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    tokens = text.split()

    if not tokens:
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if chunk_overlap < 0:
        raise ValueError("chunk_overlap cannot be negative")

    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")

    if len(tokens) <= chunk_size:
        return [text.strip()]

    chunks = []
    start = 0

    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        chunk = " ".join(tokens[start:end]).strip()

        if chunk:
            chunks.append(chunk)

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
    chunk_counter = 1

    for section in sections:
        section_chunks = split_text_into_chunks(
            section["text"],
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

        for chunk_index, text in enumerate(section_chunks):
            chunks.append(
                {
                    "chunk_id": f"chunk_{chunk_counter:04d}",
                    "chunk_index": chunk_index,
                    "section": section["section"],
                    "page_number": section["page_number"],
                    "text": text,
                }
            )

            chunk_counter += 1

    return chunks
