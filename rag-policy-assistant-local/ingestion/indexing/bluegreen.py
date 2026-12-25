"""Rebuild into a second collection while the live one keeps serving, then move over in steps.

    python -m ingestion.indexing.bluegreen build          # new candidate collection
    python -m ingestion.indexing.bluegreen shadow on|off  # also search the candidate, log the overlap
    python -m ingestion.indexing.bluegreen canary 10      # answer 10% of questions from the candidate
    python -m ingestion.indexing.bluegreen switch         # make the candidate live
    python -m ingestion.indexing.bluegreen rollback
    python -m ingestion.indexing.bluegreen retire         # stop updating the old collection
    python -m ingestion.indexing.bluegreen status

While a candidate or a previous collection exists, ingestion writes every change to it too.
To change the embedding model, set OPENAI_EMBEDDING_MODEL for the build only; each
collection remembers its own model.
"""
import logging
import os
import sys
import time
from pathlib import Path

from ingestion.indexing import active, uploader

logger = logging.getLogger(__name__)


def _client():
    return uploader.chromadb.PersistentClient(path=uploader.CHROMA_PERSIST_PATH)


def current() -> dict:
    return active.read(uploader.CHROMA_PERSIST_PATH, uploader.CHROMA_COLLECTION_NAME)


def _save(pointer: dict) -> None:
    active.write(uploader.CHROMA_PERSIST_PATH, pointer)


def _published(name: str) -> dict[str, str]:
    """File name -> content hash, as that collection's registry records it."""
    registry = uploader.Registry(active.registry_path(uploader.CHROMA_PERSIST_PATH, name,
                                                      uploader.CHROMA_COLLECTION_NAME))
    try:
        return registry.published()
    finally:
        registry.close()


def validate(candidate: str, data_dir: Path) -> None:
    """Every file that is searchable now, and still exists, must be searchable after the move, unchanged."""
    present = {f.name for f in uploader.source_files(data_dir)}
    live, new = _published(current()["active"]), _published(candidate)
    behind = sorted(n for n in live.keys() & present if new.get(n) != live[n])
    searchable = _client().get_collection(candidate).count()
    if not searchable or behind:
        raise ValueError(f"{candidate} is missing or behind on {len(behind)} document(s): {', '.join(behind[:10])}")


def build(data_dir: Path, name: str | None = None) -> str:
    name = name or f"{uploader.CHROMA_COLLECTION_NAME}_{time.strftime('%Y%m%d%H%M%S')}"
    pointer = current()
    if name == pointer["active"]:
        raise ValueError("Cannot build over the live collection")
    pointer["models"] = {**pointer["models"], pointer["active"]: uploader.embedding_model(pointer["active"]),
                         name: os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")}
    pointer.update(candidate=name, canary=0, shadow=False)
    _save(pointer)
    uploader.TARGET = name
    try:
        uploader.ingest_all_files(data_dir)
    except RuntimeError as error:
        logger.warning("%s", error)  # validation decides whether that matters
    finally:
        uploader.TARGET = None
    return name


def _candidate() -> str:
    name = current()["candidate"]
    if not name:
        raise ValueError("No candidate; run build first")
    return name


def canary(percent: int, data_dir: Path) -> None:
    if not 0 <= percent <= 100:
        raise ValueError("Canary must be 0 to 100")
    if percent:
        validate(_candidate(), data_dir)
    _save({**current(), "canary": percent})


def shadow(on: bool) -> None:
    _candidate()
    _save({**current(), "shadow": on})


def switch(data_dir: Path) -> str:
    name, pointer = _candidate(), current()
    validate(name, data_dir)
    _save({**pointer, "active": name, "previous": pointer["active"], "candidate": None, "canary": 0,
           "shadow": False})
    return name


def rollback() -> str:
    pointer = current()
    if not pointer["previous"]:
        raise ValueError("Nothing to roll back to")
    _client().get_collection(pointer["previous"])  # fails if it was removed
    _save({**pointer, "active": pointer["previous"], "previous": pointer["active"], "canary": 0, "shadow": False})
    return pointer["previous"]


def retire() -> None:
    _save({**current(), "previous": None, "candidate": None, "canary": 0, "shadow": False})


def main(args: list[str]) -> None:
    data_dir = Path("data/raw")
    with uploader.ingestion_lock():
        if args == ["build"]:
            name = build(data_dir)
            validate(name, data_dir)
            logger.info("Built and checked %s. Next: shadow on, canary N, or switch", name)
        elif len(args) == 2 and args[0] == "canary" and args[1].isdigit():
            canary(int(args[1]), data_dir)
            logger.info("%s%% of questions use the candidate", args[1])
        elif len(args) == 2 and args[0] == "shadow" and args[1] in ("on", "off"):
            shadow(args[1] == "on")
            logger.info("Shadow testing %s; the backend log shows the overlap", args[1])
        elif args == ["switch"]:
            logger.info("%s is live", switch(data_dir))
        elif args == ["rollback"]:
            logger.info("%s is live again", rollback())
        elif args == ["retire"]:
            retire()
            logger.info("Only the live collection is updated now")
        elif args == ["status"]:
            logger.info("%s", current())
        else:
            sys.exit("Usage: python -m ingestion.indexing.bluegreen build | shadow on|off | canary N | "
                     "switch | rollback | retire | status")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ValueError, uploader.Busy) as error:
        sys.exit(str(error))
