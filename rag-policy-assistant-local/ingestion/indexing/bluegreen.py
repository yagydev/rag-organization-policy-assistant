"""Rebuild into a second collection while the live one keeps serving, then switch.

    python -m ingestion.indexing.bluegreen build          # embeds every file again
    python -m ingestion.indexing.bluegreen switch NAME
    python -m ingestion.indexing.bluegreen rollback
    python -m ingestion.indexing.bluegreen status

To change the embedding model, set OPENAI_EMBEDDING_MODEL for the build, then keep it
in .env and restart the backend right after the switch.
"""
import logging
import sys
import time
from pathlib import Path

from ingestion.indexing import active, uploader

logger = logging.getLogger(__name__)


def _client():
    return uploader.chromadb.PersistentClient(path=uploader.CHROMA_PERSIST_PATH)


def _live_documents(name: str) -> set[str]:
    found = _client().get_collection(name).get(where={"is_current": "True"}, include=["metadatas"])
    return {m["document_name"] for m in found["metadatas"]}


def current() -> dict:
    return active.read(uploader.CHROMA_PERSIST_PATH, uploader.CHROMA_COLLECTION_NAME)


def validate(candidate: str, data_dir: Path) -> None:
    """Every file that is searchable now, and still exists, must be searchable after the switch."""
    present = {f.name for f in uploader.source_files(data_dir)}
    new = _live_documents(candidate)
    missing = sorted((_live_documents(current()["active"]) & present) - new)
    if not new or missing:
        raise ValueError(f"{candidate} is missing {len(missing)} document(s): {', '.join(missing[:10])}")
    registry = uploader.Registry(active.registry_path(uploader.CHROMA_PERSIST_PATH, candidate,
                                                      uploader.CHROMA_COLLECTION_NAME))
    try:
        configs = registry.configs()
    finally:
        registry.close()
    if configs != {uploader.pipeline_config()}:
        raise ValueError(f"{candidate} was built with {sorted(configs)}, but the current settings are "
                         f"{uploader.pipeline_config()}. Match OPENAI_EMBEDDING_MODEL or rebuild.")


def build(data_dir: Path, name: str | None = None) -> str:
    name = name or f"{uploader.CHROMA_COLLECTION_NAME}_{time.strftime('%Y%m%d%H%M%S')}"
    if name == current()["active"]:
        raise ValueError("Cannot build over the live collection")
    uploader.TARGET = name
    try:
        uploader.ingest_all_files(data_dir)
    except RuntimeError as error:
        logger.warning("%s", error)  # validation below decides whether that matters
    finally:
        uploader.TARGET = None
    return name


def switch(name: str, data_dir: Path) -> None:
    live = current()["active"]
    if name == live:
        raise ValueError(f"{name} is already live")
    validate(name, data_dir)
    active.write(uploader.CHROMA_PERSIST_PATH, name, live)


def rollback() -> str:
    pointer = current()
    if not pointer["previous"]:
        raise ValueError("Nothing to roll back to")
    _client().get_collection(pointer["previous"])  # fails if it was removed
    active.write(uploader.CHROMA_PERSIST_PATH, pointer["previous"], pointer["active"])
    return pointer["previous"]


def main(args: list[str]) -> None:
    data_dir = Path("data/raw")
    with uploader.ingestion_lock():
        if args == ["build"]:
            name = build(data_dir)
            validate(name, data_dir)
            logger.info("Built and checked %s. Make it live with: switch %s", name, name)
        elif len(args) == 2 and args[0] == "switch":
            switch(args[1], data_dir)
            logger.info("%s is live", args[1])
        elif args == ["rollback"]:
            logger.info("%s is live again (changes indexed since the switch are not in it)", rollback())
        elif args == ["status"]:
            logger.info("%s; collections: %s", current(), sorted(c.name for c in _client().list_collections()
                                                                  if not c.name.startswith("ask-")))
        else:
            sys.exit("Usage: python -m ingestion.indexing.bluegreen build | switch NAME | rollback | status")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ValueError, uploader.Busy) as error:
        sys.exit(str(error))
