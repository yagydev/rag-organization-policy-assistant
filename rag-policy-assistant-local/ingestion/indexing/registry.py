"""SQLite record of what is published and every ingestion attempt.

It lives inside the index folder, so backing up or replacing the index keeps the two together.
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Registry:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS documents(
                name TEXT PRIMARY KEY, document_id TEXT NOT NULL, version INTEGER NOT NULL,
                content_hash TEXT NOT NULL, config TEXT NOT NULL, chunk_count INTEGER NOT NULL,
                status TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS jobs(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, version INTEGER NOT NULL,
                status TEXT NOT NULL, error TEXT, started_at TEXT NOT NULL, finished_at TEXT);
        """)

    def close(self) -> None:
        self.db.close()

    def document(self, name: str):
        return self.db.execute("SELECT * FROM documents WHERE name=?", (name,)).fetchone()

    def configs(self) -> set[str]:
        return {row[0] for row in self.db.execute("SELECT DISTINCT config FROM documents WHERE status='ACTIVE'")}

    def published(self) -> dict[str, str]:
        return dict(self.db.execute("SELECT name, content_hash FROM documents WHERE status='ACTIVE'").fetchall())

    def start(self, name: str, version: int) -> int:
        with self.db:
            return self.db.execute(
                "INSERT INTO jobs(name, version, status, started_at) VALUES(?,?,'PROCESSING',?)",
                (name, version, _now())).lastrowid

    def fail(self, job: int, error: str) -> None:
        with self.db:
            self.db.execute("UPDATE jobs SET status='FAILED', error=?, finished_at=? WHERE id=?",
                            (error[:300], _now(), job))

    def publish(self, name: str, document_id: str, version: int, content_hash: str,
                config: str, chunk_count: int, job: int | None = None) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO documents VALUES(?,?,?,?,?,?,'ACTIVE',?)",
                            (name, document_id, version, content_hash, config, chunk_count, _now()))
            if job is not None:
                self.db.execute("UPDATE jobs SET status='ACTIVE', finished_at=? WHERE id=?", (_now(), job))

    def mark_deleted(self, name: str) -> None:
        with self.db:
            self.db.execute("UPDATE documents SET status='DELETED', updated_at=? WHERE name=?", (_now(), name))

    def summary(self) -> tuple[dict, list]:
        documents = dict(self.db.execute("SELECT status, COUNT(*) FROM documents GROUP BY status").fetchall())
        # files whose latest attempt did not finish
        unfinished = self.db.execute(
            "SELECT name, status, error FROM jobs WHERE id IN (SELECT MAX(id) FROM jobs GROUP BY name) "
            "AND status != 'ACTIVE' ORDER BY name").fetchall()
        return documents, [tuple(row) for row in unfinished]
