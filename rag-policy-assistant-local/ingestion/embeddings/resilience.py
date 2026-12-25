"""Checkpoints, pacing and retries for embedding calls."""
import json
import logging
import random
import sqlite3
import time
from hashlib import sha256
from pathlib import Path

logger = logging.getLogger(__name__)


class Cache:
    """One row per embedded text, saved after every batch, so a failed file resumes where it stopped.

    Holds a hash and a vector, never the text.
    """

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30)
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS vectors(key TEXT PRIMARY KEY, vector TEXT NOT NULL)")

    @staticmethod
    def key(model: str, text: str) -> str:
        return sha256(f"{model}\0{text}".encode()).hexdigest()

    def get(self, key: str):
        row = self.db.execute("SELECT vector FROM vectors WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, items: list[tuple[str, list[float]]]) -> None:
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO vectors VALUES(?,?)",
                                [(key, json.dumps(vector)) for key, vector in items])

    def close(self) -> None:
        self.db.close()


class Pacer:
    """Keeps under a tokens-per-minute budget (estimated at four characters a token). 0 turns it off."""

    def __init__(self, tokens_per_minute: int, clock=time.monotonic, sleep=time.sleep):
        self.limit, self.clock, self.sleep = tokens_per_minute, clock, sleep
        self.free_at = 0.0

    def wait(self, texts: list[str]) -> None:
        if not self.limit:
            return
        now = self.clock()
        if self.free_at > now:
            self.sleep(self.free_at - now)
        self.free_at = max(now, self.free_at) + 60 * (sum(map(len, texts)) / 4) / self.limit


def with_retries(call, transient: tuple, attempts: int = 5, sleep=time.sleep):
    for attempt in range(1, attempts + 1):
        try:
            return call()
        except transient as error:
            if attempt == attempts:
                raise
            # doubling wait with jitter, so retries do not arrive together
            delay = min(2 ** attempt, 60) * (0.5 + random.random() / 2)
            logger.warning("%s; retrying in %.0fs (%d/%d)", type(error).__name__, delay, attempt, attempts)
            sleep(delay)
