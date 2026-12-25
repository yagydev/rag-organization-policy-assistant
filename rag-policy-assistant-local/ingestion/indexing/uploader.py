import fcntl
import logging
import os
import sys
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

import chromadb
from dotenv import load_dotenv

from ingestion.processing.file_loader import load_file, SUPPORTED_EXTENSIONS
from ingestion.processing.text_cleaner import clean_text
from ingestion.chunking.policy_chunker import create_chunks, CHUNK_SIZE, CHUNK_OVERLAP
from ingestion.embeddings.embedder import generate_embeddings_for_chunks
from ingestion.indexing.registry import Registry
from ingestion.indexing import active
from ingestion.indexing.departments import SHARED, department_for, load_rules
from ingestion.indexing import metadata as file_rules

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

load_dotenv(dotenv_path=Path.cwd() / ".env")

CHROMA_PERSIST_PATH = os.getenv("CHROMA_PERSIST_PATH", "./chroma_db")
CHROMA_COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "policy_chunks")

# Raise this when loading, cleaning or chunking changes, so unchanged files are indexed again.
PIPELINE_VERSION = 1


def embedding_model(name: str | None = None) -> str:
    """A collection keeps the model it was built with; mixing models would break search."""
    models = active.read(CHROMA_PERSIST_PATH, CHROMA_COLLECTION_NAME)["models"]
    return models.get(name or collection_name()) or os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")


def pipeline_config() -> str:
    return f"{PIPELINE_VERSION}|{CHUNK_SIZE}|{CHUNK_OVERLAP}|{embedding_model()}"


TARGET: str | None = None  # set while building a second collection


def collection_name() -> str:
    return TARGET or active.read(CHROMA_PERSIST_PATH, CHROMA_COLLECTION_NAME)["active"]


def registry_file() -> Path:
    return active.registry_path(CHROMA_PERSIST_PATH, collection_name(), CHROMA_COLLECTION_NAME)


def open_registry() -> Registry:
    return Registry(registry_file())


class Busy(RuntimeError):
    pass


@contextmanager
def ingestion_lock():
    """One writer at a time: two could publish over each other."""
    Path(CHROMA_PERSIST_PATH).mkdir(parents=True, exist_ok=True)
    with open(Path(CHROMA_PERSIST_PATH) / "ingestion.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Busy("Another ingestion run is in progress") from None
        yield


class Rules:
    """The optional department and metadata files beside the source folder."""

    FILES = ("departments.json", "metadata.json")

    def __init__(self, data_dir: Path):
        self.departments = load_rules(data_dir.parent / "departments.json")
        self.metadata = file_rules.load_rules(data_dir.parent / "metadata.json")

    def for_file(self, path: Path) -> dict:
        return {
            "department": department_for(path.name, self.departments),
            **file_rules.metadata_for(path, self.metadata),
            "access_level": "Internal Use",
        }


def get_collection():
    client = chromadb.PersistentClient(path=CHROMA_PERSIST_PATH)
    return client.get_or_create_collection(
        name=collection_name(),
        metadata={"hnsw:space": "cosine"},
    )


def document_id_for(path: Path) -> str:
    """Stable across runs: adding or removing other files never renumbers a document."""
    return "DOC-" + sha256(path.name.encode()).hexdigest()[:20]


def live_chunks(collection, name: str, include: list[str]) -> dict:
    return collection.get(where={"$and": [{"document_name": name}, {"is_current": "True"}]}, include=include)


def apply_metadata(collection, name: str, metadata: dict) -> bool:
    """Change who can read a file, its type or its date. Metadata only: nothing is embedded."""
    wanted = {k: metadata[k] for k in ("department", "policy_type", "effective_date") if k in metadata}
    live = live_chunks(collection, name, ["metadatas"])
    if all(m.get(k) == v for m in live["metadatas"] for k, v in wanted.items()):
        return False
    collection.update(ids=live["ids"], metadatas=[{**m, **wanted} for m in live["metadatas"]])
    return True


def ingest_file(file_path: Path, document_id: str, metadata: dict, registry: Registry) -> str:
    """Publish one file. Returns "indexed", "unchanged" or "adopted".

    New chunks are stored hidden (is_current "False") and only switched on once all are present,
    so search keeps using the previous version until then.
    """
    name = file_path.name
    content_hash = sha256(file_path.read_bytes()).hexdigest()
    config = pipeline_config()
    collection = get_collection()
    row = registry.document(name)

    if (row and row["status"] == "ACTIVE" and row["content_hash"] == content_hash and row["config"] == config
            and len(live_chunks(collection, name, [])["ids"]) == row["chunk_count"]):
        return "updated" if apply_metadata(collection, name, metadata) else "unchanged"

    version = 1 if row is None else row["version"] + (row["content_hash"] != content_hash)

    try:
        cleaned_pages = [
            {"page_number": p["page_number"], "text": clean_text(p["text"])}
            for p in load_file(file_path)
        ]
        chunks = create_chunks(cleaned_pages)
        if not chunks:
            raise ValueError("No chunks were created from the file")
    except Exception as error:
        # an unreadable file is an attempt too, so --status lists it
        registry.fail(registry.start(name, version), f"{type(error).__name__}: {error}")
        raise

    if row is None:
        # Indexed before the registry existed: record it without paying to embed the same text again.
        existing = live_chunks(collection, name, ["documents", "metadatas"])
        if (sorted(existing["documents"] or []) == sorted(c["text"] for c in chunks)
                and all(m.get("document_id") == document_id for m in existing["metadatas"])):
            apply_metadata(collection, name, metadata)
            registry.publish(name, document_id, 1, content_hash, config, len(chunks))
            return "adopted"

    job = registry.start(name, version)
    try:
        embedded_chunks = generate_embeddings_for_chunks(chunks, batch_size=50, model=embedding_model())

        if len(embedded_chunks) != len(chunks):
            raise ValueError("Incomplete embedding response")

        ids = [f"{name}::j{job}::{chunk['chunk_id']}" for chunk in embedded_chunks]
        metadatas = [
            {
                "chunk_id": chunk["chunk_id"],
                "document_id": document_id,
                "document_name": name,
                "page_number": chunk["page_number"],
                "section": chunk["section"],
                "department": metadata.get("department", SHARED),
                "policy_type": metadata.get("policy_type", ""),
                "version": str(version),
                "effective_date": metadata.get("effective_date", ""),
                "is_current": "False",
                "access_level": metadata.get("access_level", "Internal Use"),
            }
            for chunk in embedded_chunks
        ]
        collection.upsert(
            ids=ids,
            embeddings=[chunk["embedding"] for chunk in embedded_chunks],
            documents=[chunk["text"] for chunk in embedded_chunks],
            metadatas=metadatas,
        )

        if len(collection.get(ids=ids, include=[])["ids"]) != len(ids):
            raise RuntimeError("Not every chunk was stored; the previous version stays published")

        previous = collection.get(where={"document_name": name}, include=["metadatas"])
        old = [(key, meta) for key, meta in zip(previous["ids"], previous["metadatas"]) if key not in set(ids)]
        # one write switches the new chunks on and the old ones off
        collection.update(
            ids=ids + [key for key, _ in old],
            metadatas=[{**m, "is_current": "True"} for m in metadatas]
            + [{**m, "is_current": "False"} for _, m in old],
        )
        if old:
            collection.delete(ids=[key for key, _ in old])
        registry.publish(name, document_id, version, content_hash, config, len(ids), job)
    except BaseException as error:
        registry.fail(job, f"{type(error).__name__}: {error}")
        raise

    return "indexed"


def source_files(data_dir: Path) -> list[Path]:
    return sorted(f for f in data_dir.iterdir() if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS)


def remove_deleted_files(data_dir: Path, apply: bool = False, registry: Registry | None = None,
                         only: set[str] | None = None) -> list[str]:
    """List indexed documents whose file is gone; delete their chunks only when apply is True."""
    present = {f.name for f in source_files(data_dir)}
    if not present:
        raise ValueError(f"No source files in {data_dir}; refusing to treat every document as deleted")
    collection = get_collection()
    records = collection.get(include=["metadatas"])
    gone: dict[str, list[str]] = {}
    for chunk_id, meta in zip(records["ids"], records["metadatas"]):
        name = (meta or {}).get("document_name")
        if name and name not in present and (only is None or name in only):
            gone.setdefault(name, []).append(chunk_id)
    for name, ids in sorted(gone.items()):
        logger.info("%s: %s (%d chunks)", "Removing" if apply else "Deleted file still indexed", name, len(ids))
        if apply:
            collection.delete(ids=ids)
            if registry:
                registry.mark_deleted(name)
    return sorted(gone)


@contextmanager
def target(name: str):
    global TARGET
    before, TARGET = TARGET, name
    try:
        yield
    finally:
        TARGET = before


def mirrors() -> list[str]:
    """Empty while a build is in progress: that run writes only its own collection."""
    if TARGET:
        return []
    return active.mirrors(active.read(CHROMA_PERSIST_PATH, CHROMA_COLLECTION_NAME))


def prune(data_dir: Path) -> list[str]:
    """Remove deleted files from the live collection and every mirror."""
    gone: set[str] = set()
    for name in [collection_name(), *mirrors()]:
        with target(name):
            registry = open_registry()
            try:
                gone.update(remove_deleted_files(data_dir, apply=True, registry=registry))
                os.utime(registry.path)
            finally:
                registry.close()
    return sorted(gone)


def _ingest_folder(data_dir: Path) -> tuple[dict[str, int], list[str]]:
    files = source_files(data_dir)
    counts = {"indexed": 0, "unchanged": 0, "adopted": 0, "updated": 0}
    failed: list[str] = []
    rules = Rules(data_dir)

    if not files:
        logger.warning(f"No supported files found in {data_dir}. Supported: {SUPPORTED_EXTENSIONS}")
        return counts, failed

    logger.info(f"Found {len(files)} file(s) to check in {collection_name()}")

    registry = open_registry()
    try:
        for i, file_path in enumerate(files, 1):
            try:
                result = ingest_file(
                    file_path,
                    document_id=document_id_for(file_path),
                    metadata=rules.for_file(file_path),
                    registry=registry,
                )
                counts[result] += 1
                if result in ("indexed", "updated"):
                    logger.info(f"{result.title()} [{i}/{len(files)}]: {file_path.name}")
            except Exception as e:
                failed.append(file_path.name)
                logger.error(f"Failed to ingest {file_path.name}: {e}")
    finally:
        if counts["updated"]:
            os.utime(registry.path)
        registry.close()

    logger.info("Indexed %(indexed)d, unchanged %(unchanged)d, recorded without re-embedding %(adopted)d, metadata updated %(updated)d", counts)
    return counts, failed


def ingest_all_files(data_dir: Path) -> dict[str, int]:
    counts, failed = _ingest_folder(data_dir)
    total = len(source_files(data_dir))
    for name in mirrors():
        with target(name):
            _, behind = _ingest_folder(data_dir)
            if behind:
                logger.warning("%s is behind on %d file(s)", name, len(behind))
    if failed:
        raise RuntimeError(f"{len(failed)} of {total} files failed: {', '.join(failed)}")
    return counts


def main(args: list[str]) -> None:
    if args not in ([], ["--prune-preview"], ["--prune"], ["--status"]):
        sys.exit("Usage: python -m ingestion.indexing.uploader [--status | --prune-preview | --prune]")
    data_dir = Path("data/raw")
    registry = open_registry()
    with ingestion_lock():
        if args == ["--status"]:
            documents, unfinished = registry.summary()
            logger.info("Documents: %s", documents or "none recorded yet")
            for name, status, error in unfinished:
                logger.info("%s: %s %s", status, name, error or "")
        elif args:
            # only looks at what is indexed; nothing is embedded
            apply = args == ["--prune"]
            gone = prune(data_dir) if apply else remove_deleted_files(data_dir)
            logger.info("%d deleted file(s) %s", len(gone), "removed" if apply else "found")
        else:
            logger.info(f"Starting ingestion — supported types: {SUPPORTED_EXTENSIONS}")
            try:
                ingest_all_files(data_dir)
            finally:
                stale = remove_deleted_files(data_dir) if source_files(data_dir) else []
                if stale:
                    logger.warning("Run with --prune to remove %d deleted file(s) from the index", len(stale))
            logger.info("Done. Restart the backend so it reads the new chunks.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Busy as error:
        sys.exit(str(error))
