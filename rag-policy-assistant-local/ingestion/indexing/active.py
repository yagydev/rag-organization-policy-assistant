"""Which collection is live (blue-green), kept in a small file beside the index."""
import json
import os
from hashlib import sha256
from pathlib import Path

DEFAULT = "policy_chunks"


def _pointer(persist) -> Path:
    return Path(persist) / "active_collection.json"


def read(persist, default: str = DEFAULT) -> dict:
    pointer = {"active": default, "previous": None, "candidate": None, "canary": 0, "shadow": False, "models": {}}
    path = _pointer(persist)
    if path.exists():
        pointer.update(json.loads(path.read_text(encoding="utf-8")))
    return pointer


def write(persist, pointer: dict) -> None:
    path = _pointer(persist)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(pointer), encoding="utf-8")
    os.replace(temporary, path)  # readers see the old pointer or the new one, never half of it


def mirrors(pointer: dict) -> list[str]:
    """Other collections that ingestion keeps up to date: the one being tried and the one to roll back to."""
    names = [pointer["candidate"], pointer["previous"]]
    return [n for n in dict.fromkeys(names) if n and n != pointer["active"]]


def in_canary(query: str, percent: int) -> bool:
    """The same question always goes to the same side."""
    return int(sha256(query.strip().lower().encode()).hexdigest(), 16) % 100 < percent


def registry_path(persist, collection: str, default: str = DEFAULT) -> Path:
    suffix = "" if collection == default else f".{collection}"
    return Path(persist) / f"ingestion_registry{suffix}.sqlite"


def stamp(persist, default: str = DEFAULT) -> tuple:
    """Changes whenever another process publishes or switches."""
    pointer = read(persist, default)
    paths = [_pointer(persist)] + [registry_path(persist, n, default) for n in [pointer["active"], *mirrors(pointer)]]
    return tuple(p.stat().st_mtime_ns if p.exists() else 0 for p in paths)
