"""Which collection is live (blue-green), kept in a small file beside the index."""
import json
import os
from pathlib import Path

DEFAULT = "policy_chunks"


def _pointer(persist) -> Path:
    return Path(persist) / "active_collection.json"


def read(persist, default: str = DEFAULT) -> dict:
    path = _pointer(persist)
    if not path.exists():
        return {"active": default, "previous": None}
    return json.loads(path.read_text(encoding="utf-8"))


def write(persist, active: str, previous: str) -> None:
    path = _pointer(persist)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"active": active, "previous": previous}), encoding="utf-8")
    os.replace(temporary, path)  # readers see the old pointer or the new one, never half of it


def registry_path(persist, collection: str, default: str = DEFAULT) -> Path:
    suffix = "" if collection == default else f".{collection}"
    return Path(persist) / f"ingestion_registry{suffix}.sqlite"


def stamp(persist, default: str = DEFAULT) -> tuple:
    """Changes whenever another process publishes or switches."""
    name = read(persist, default)["active"]
    return tuple(p.stat().st_mtime_ns if p.exists() else 0
                 for p in (_pointer(persist), registry_path(persist, name, default)))
