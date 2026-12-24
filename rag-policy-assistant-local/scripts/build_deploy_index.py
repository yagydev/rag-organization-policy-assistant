"""Build deploy/chroma_db: a copy of the local index without personal documents.

Chunks and embeddings are copied as-is (no OpenAI calls). A fresh database is
written instead of deleting from a copy, so removed text cannot linger in
free SQLite pages.

Usage: python3 -m scripts.build_deploy_index [--dry-run]
"""
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

import chromadb

from ingestion.indexing import active

SOURCE = Path("chroma_db")
TARGET = Path("deploy/chroma_db")
COLLECTION = "policy_chunks"
BATCH = 500

PERSONAL = re.compile(
    r"khushboo|ajay|sita|resume|(?<![a-z])cv(?![a-z])|_sop|cover ?letter|introduction"
    r"|job switch|portfolio|points to cover in story|about[- ]?me|project (story|details)|prep-init",
    re.IGNORECASE,
)


REDACTIONS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email]"),
    (re.compile(r"(?<!\d)(\+?91[- ]?)?[6-9]\d{9}(?!\d)"), "[phone]"),
    (re.compile(r"(https?://)?(www\.)?linkedin\.com/in/[\w%-]+/?", re.IGNORECASE), "[profile link]"),
    (re.compile(r"github\.com/[\w.-]+", re.IGNORECASE), "github.com/[user]"),
    (re.compile(r"\b(khushboo\w*(\s+garg)?|garg|ajay(\s+kumar)?(\s+gupta)?|yagy\w*)\b", re.IGNORECASE), "[name]"),
]


def redact(text: str) -> tuple[str, int]:
    total = 0
    for pattern, replacement in REDACTIONS:
        text, n = pattern.subn(replacement, text)
        total += n
    return text, total


def main() -> None:
    dry_run = "--dry-run" in sys.argv

    source = chromadb.PersistentClient(path=str(SOURCE)).get_collection(active.read(SOURCE, COLLECTION)["active"])
    data = source.get(include=["documents", "metadatas", "embeddings"])

    keep = [i for i, m in enumerate(data["metadatas"]) if not PERSONAL.search(m["document_name"])]
    names = Counter(m["document_name"] for m in data["metadatas"])
    removed = sorted(n for n in names if PERSONAL.search(n))

    print(f"Source: {len(names)} documents, {len(data['ids'])} chunks")
    print(f"Excluding {len(removed)} personal documents:")
    for n in removed:
        print(f"  - {n}")
    print(f"Deploy index: {len(names) - len(removed)} documents, {len(keep)} chunks")

    if dry_run:
        return

    if TARGET.exists():
        shutil.rmtree(TARGET)
    TARGET.parent.mkdir(parents=True, exist_ok=True)

    target = chromadb.PersistentClient(path=str(TARGET)).create_collection(
        COLLECTION, metadata={"hnsw:space": "cosine"}
    )
    redacted = 0
    for start in range(0, len(keep), BATCH):
        idx = keep[start : start + BATCH]
        docs = []
        for i in idx:
            text, n = redact(data["documents"][i])
            redacted += n
            docs.append(text)
        target.add(
            ids=[data["ids"][i] for i in idx],
            documents=docs,
            metadatas=[data["metadatas"][i] for i in idx],
            embeddings=[data["embeddings"][i] for i in idx],
        )
    print(f"Redacted {redacted} personal details in kept chunks")
    print(f"Wrote {target.count()} chunks to {TARGET}")


if __name__ == "__main__":
    main()
