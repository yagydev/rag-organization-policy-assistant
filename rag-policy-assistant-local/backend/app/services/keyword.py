"""Keyword (BM25) search over the published chunks, held in memory with SQLite FTS5."""
import re
import sqlite3
import threading
from pathlib import Path

STOP = set("""a an and are as at be by can could do does for from give how i if in is it its me of on or our
should tell that the their them these this those to was we what when where which who why will with would
you your explain describe please about""".split())

_lock = threading.Lock()
_cache: dict = {}  # collection id -> (stamp, database)


def _database(collection, registry: Path):
    """Rebuilt whenever ingestion publishes something (the registry file changes)."""
    stamp = (str(registry), registry.stat().st_mtime_ns if registry.exists() else 0)
    if _cache.get(collection.id, (None,))[0] != stamp:
        records = collection.get(where={"is_current": "True"}, include=["documents", "metadatas"])
        db = sqlite3.connect(":memory:", check_same_thread=False)
        db.execute("CREATE VIRTUAL TABLE chunks USING fts5(body, id UNINDEXED, department UNINDEXED, "
                   "tokenize='porter unicode61')")
        db.executemany("INSERT INTO chunks VALUES(?,?,?)", (
            (f"{m.get('document_name', '')} {m.get('section', '')}\n{text}", key, m.get("department", ""))
            for key, text, m in zip(records["ids"], records["documents"], records["metadatas"])))
        _cache[collection.id] = (stamp, db)
    return _cache[collection.id][1]


def search(collection, registry: Path, query: str, departments, limit: int) -> list[str]:
    """Ids of the best keyword matches. departments=None means every department."""
    words = [w for w in dict.fromkeys(re.findall(r"\w+", query.lower())) if w not in STOP][:32]
    if not words or (departments is not None and not departments):
        return []
    sql = "SELECT id FROM chunks WHERE chunks MATCH ?"
    args = [" OR ".join(f'"{w}"' for w in words)]
    if departments is not None:
        sql += f" AND department IN ({','.join('?' * len(departments))})"
        args += sorted(departments)
    with _lock:
        rows = _database(collection, registry).execute(sql + " ORDER BY rank LIMIT ?", args + [limit]).fetchall()
    return [row[0] for row in rows]
