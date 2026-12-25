"""Background ingestion: a durable queue over data/raw with retries and a dead-letter state.

    python -m ingestion.indexing.worker            # watch the folder until Ctrl-C
    python -m ingestion.indexing.worker --once     # one pass
    python -m ingestion.indexing.worker --status | --retry-dead
"""
import argparse
import logging
import os
import sqlite3
import time
from pathlib import Path

from ingestion.indexing import uploader

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 30
# more than this vanishing at once looks like a moved or unmounted folder, not deletions
MASS_DELETE_SHARE = 0.2
MASS_DELETE_FLOOR = 5


class Queue:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS queue(
                name TEXT PRIMARY KEY, signature TEXT NOT NULL, status TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0, available_at REAL NOT NULL DEFAULT 0, error TEXT)""")
            self.db.execute("CREATE TABLE IF NOT EXISTS missing(name TEXT PRIMARY KEY)")

    def scan(self, data_dir: Path) -> None:
        """Queue new and changed files. Seeing the same file again changes nothing."""
        rules = ",".join(str(p.stat().st_mtime_ns) if p.exists() else "0"
                         for p in (data_dir.parent / f for f in uploader.Rules.FILES))
        targets = "+".join([uploader.collection_name(), *uploader.mirrors()])
        seen = []
        for path in uploader.source_files(data_dir):
            info = path.stat()
            signature = f"{info.st_mtime_ns}:{info.st_size}:{rules}:{targets}:{uploader.pipeline_config()}"
            seen.append(path.name)
            with self.db:
                self.db.execute("""INSERT INTO queue(name, signature, status) VALUES(?,?,'PENDING')
                    ON CONFLICT(name) DO UPDATE SET signature=excluded.signature, status='PENDING',
                    attempts=0, available_at=0, error=NULL WHERE queue.signature != excluded.signature""",
                                (path.name, signature))
        with self.db:
            for (name,) in self.db.execute("SELECT name FROM queue").fetchall():
                if name not in seen:
                    self.db.execute("DELETE FROM queue WHERE name=?", (name,))

    def missing(self, names: list[str]) -> set[str]:
        """Record what is missing now and return what was already missing on the last pass."""
        with self.db:
            before = {row[0] for row in self.db.execute("SELECT name FROM missing")}
            self.db.execute("DELETE FROM missing")
            self.db.executemany("INSERT INTO missing VALUES(?)", [(n,) for n in names])
        return before & set(names)

    def recover(self) -> None:
        """A job left PROCESSING belongs to a worker that stopped; run it again."""
        with self.db:
            self.db.execute("UPDATE queue SET status='PENDING' WHERE status='PROCESSING'")

    def due(self, now: float) -> list[tuple[str, int]]:
        return self.db.execute("SELECT name, attempts FROM queue WHERE status='PENDING' AND available_at<=? "
                               "ORDER BY name", (now,)).fetchall()

    def set(self, name: str, status: str, attempts: int = 0, available_at: float = 0, error: str | None = None):
        with self.db:
            self.db.execute("UPDATE queue SET status=?, attempts=?, available_at=?, error=? WHERE name=?",
                            (status, attempts, available_at, error, name))

    def retry_dead(self) -> int:
        with self.db:
            return self.db.execute("UPDATE queue SET status='PENDING', attempts=0, available_at=0 "
                                   "WHERE status='DEAD'").rowcount

    def report(self) -> tuple[dict, list]:
        counts = dict(self.db.execute("SELECT status, COUNT(*) FROM queue GROUP BY status").fetchall())
        problems = self.db.execute("SELECT name, status, attempts, error FROM queue WHERE error IS NOT NULL "
                                   "ORDER BY name").fetchall()
        return counts, problems


def open_queue() -> Queue:
    return Queue(Path(uploader.CHROMA_PERSIST_PATH) / "ingestion_queue.sqlite")


def remove_deleted(data_dir: Path, queue: Queue) -> int:
    """Delete a file's chunks once it has been missing for two passes (editors replace files briefly)."""
    if not uploader.source_files(data_dir):
        return 0  # an empty folder never means "delete everything"
    gone = uploader.remove_deleted_files(data_dir)
    confirmed = queue.missing(gone)
    if not confirmed:
        return 0
    registry = uploader.open_registry()
    try:
        total = len(registry.published())
    finally:
        registry.close()
    if len(confirmed) > max(MASS_DELETE_FLOOR, total * MASS_DELETE_SHARE):
        logger.warning("%d of %d documents are missing; not removing them. If intended, run "
                       "python -m ingestion.indexing.uploader --prune", len(confirmed), total)
        return 0
    for name in [uploader.collection_name(), *uploader.mirrors()]:
        with uploader.target(name):
            registry = uploader.open_registry()
            try:
                uploader.remove_deleted_files(data_dir, apply=True, registry=registry, only=confirmed)
                os.utime(registry.path)
            finally:
                registry.close()
    return len(confirmed)


def run_once(data_dir: Path, queue: Queue) -> dict[str, int]:
    """Process everything that is due. Returns a count per outcome."""
    outcomes: dict[str, int] = {}
    with uploader.ingestion_lock():
        queue.recover()
        queue.scan(data_dir)
        removed = remove_deleted(data_dir, queue)
        if removed:
            outcomes["removed"] = removed
        due = queue.due(time.time())
        if not due:
            return outcomes
        rules = uploader.Rules(data_dir)
        targets = [uploader.collection_name(), *uploader.mirrors()]
        for name, attempts in due:
            queue.set(name, "PROCESSING", attempts)
            try:
                path = data_dir / name
                results = []
                for collection in targets:  # the live one first, then the candidate and previous
                    with uploader.target(collection):
                        registry = uploader.open_registry()
                        try:
                            results.append(uploader.ingest_file(
                                path, uploader.document_id_for(path), rules.for_file(path), registry))
                            if results[-1] == "updated":
                                os.utime(registry.path)
                        finally:
                            registry.close()
                result = results[0]
                queue.set(name, "DONE")
                if result != "unchanged":
                    logger.info("%s: %s", result, name)
            except Exception as error:
                attempts += 1
                # a file that cannot be read stays unreadable; other errors may pass
                dead = isinstance(error, ValueError) or attempts >= MAX_ATTEMPTS
                result = "dead" if dead else "retrying"
                queue.set(name, "DEAD" if dead else "PENDING", attempts,
                          0 if dead else time.time() + BACKOFF_SECONDS * 2 ** (attempts - 1),
                          f"{type(error).__name__}: {error}"[:300])
                logger.error("%s (attempt %d): %s: %s", result, attempts, name, error)
            outcomes[result] = outcomes.get(result, 0) + 1
    return outcomes


def main() -> None:
    parser = argparse.ArgumentParser(description="Watch data/raw and index new or changed files")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--once", action="store_true")
    group.add_argument("--status", action="store_true")
    group.add_argument("--retry-dead", action="store_true")
    parser.add_argument("--interval", type=int, default=30, help="seconds between scans")
    args = parser.parse_args()
    data_dir, queue = Path("data/raw"), open_queue()
    if args.status:
        counts, problems = queue.report()
        logger.info("Queue: %s", counts or "empty")
        for name, status, attempts, error in problems:
            logger.info("%s (%d) %s: %s", status, attempts, name, error)
    elif args.retry_dead:
        logger.info("%d file(s) queued again", queue.retry_dead())
    elif args.once:
        logger.info("Done: %s", run_once(data_dir, queue) or "nothing to do")
    else:
        logger.info("Watching %s every %ds. Ctrl-C to stop.", data_dir, args.interval)
        try:
            while True:
                try:
                    run_once(data_dir, queue)
                except uploader.Busy:
                    pass  # a manual run holds the lock; try again next time
                time.sleep(max(args.interval, 1))
        except KeyboardInterrupt:
            logger.info("Stopped")


if __name__ == "__main__":
    main()
