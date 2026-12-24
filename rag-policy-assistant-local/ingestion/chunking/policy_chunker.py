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

    in_fence = False

    for page in pages:
        for raw_line in page["text"].splitlines():
            line = raw_line.rstrip() if in_fence else raw_line.strip()
            if line.strip().startswith("```"):
                in_fence = not in_fence
            if not line.strip() and not in_fence:
                continue

            if not in_fence and not line.strip().startswith("```") and is_section_heading(line):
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


FENCE_MAX_WORDS = 1500


def _units(text: str) -> list[dict[str, Any]]:
    """Split text into atomic units: one normal line, or one whole fenced code block."""
    units, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            block = "\n".join(lines[i:j + 1])
            units.append({"text": block, "fence": True, "words": len(block.split())})
            i = j + 1
        else:
            if line.strip():
                units.append({"text": line, "fence": False, "words": len(line.split())})
            i += 1
    return units


def split_text_into_chunks(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    """Line-aware chunking: keeps newlines, never splits a fenced code block (e.g. Mermaid)."""
    units = _units(text)
    if not units:
        return []
    if sum(u["words"] for u in units) <= chunk_size and not any(u["fence"] for u in units):
        return [text.strip()]

    chunks: list[str] = []
    buf: list[dict[str, Any]] = []
    words = 0

    def flush() -> None:
        nonlocal buf, words
        if buf:
            chunks.append("\n".join(u["text"] for u in buf).strip())
        # carry a short tail of plain lines as overlap
        tail, w = [], 0
        for u in reversed(buf):
            if u["fence"] or w + u["words"] > chunk_overlap:
                break
            tail.insert(0, u)
            w += u["words"]
        buf, words = tail, w

    for u in units:
        if u["fence"]:
            if u["words"] > FENCE_MAX_WORDS:
                u = {**u, "fence": False}  # absurdly large block: fall through to word splitting below
            else:
                heads = []
                while buf and buf[-1]["text"].lstrip().startswith("#"):
                    heads.insert(0, buf.pop())
                if buf:
                    flush_buf = buf
                    chunks.append("\n".join(x["text"] for x in flush_buf).strip())
                chunks.append("\n".join([h["text"] for h in heads] + [u["text"]]).strip())
                buf, words = [], 0
                continue
        if u["words"] > chunk_size:  # one huge line (common in PDFs): split by words
            toks = u["text"].split()
            if buf:
                flush()
            step = max(chunk_size - chunk_overlap, 1)
            for k in range(0, len(toks), step):
                chunks.append(" ".join(toks[k:k + chunk_size]))
                if k + chunk_size >= len(toks):
                    break
            buf, words = [], 0
            continue
        if words + u["words"] > chunk_size and buf:
            flush()
        buf.append(u)
        words += u["words"]

    if buf:
        tail = "\n".join(x["text"] for x in buf).strip()
        if tail and (not chunks or tail != chunks[-1]):
            chunks.append(tail)
    return [c for c in chunks if c]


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
