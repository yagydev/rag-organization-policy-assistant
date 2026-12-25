"""Request ids, one log line per answer, and in-memory counters.

Nothing here records a question, a passage or an answer: only the outcome, sizes and timings.
"""
import contextvars
import json
import logging
import re
import threading
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("ask")

request_id = contextvars.ContextVar("request_id", default="-")
VALID_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class RequestIdFilter(logging.Filter):
    """Puts the current request id on every log line written while handling it."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        sent = request.headers.get("x-request-id", "")
        token = request_id.set(sent if VALID_ID.match(sent) else uuid.uuid4().hex[:16])
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id.get()
            return response
        finally:
            request_id.reset(token)


class Metrics:
    """Counters since the server started. Kept in memory: a restart begins again from zero."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        with self.lock:
            self.started = time.time()
            self.outcomes: dict[str, int] = {}
            self.latency = {"count": 0, "total_ms": 0, "max_ms": 0}
            self.stages: dict[str, dict] = {}
            self.tokens = {"input": 0, "output": 0}
            self.feedback: dict[str, int] = {}
            self.sources = {"answers_with_browser_pages": 0}

    def answer(self, outcome: str, total_ms: int, stages: dict[str, int], usage=None, browser_pages=False):
        with self.lock:
            self.outcomes[outcome] = self.outcomes.get(outcome, 0) + 1
            self.latency["count"] += 1
            self.latency["total_ms"] += total_ms
            self.latency["max_ms"] = max(self.latency["max_ms"], total_ms)
            for name, ms in stages.items():
                stage = self.stages.setdefault(name, {"count": 0, "total_ms": 0, "max_ms": 0})
                stage["count"] += 1
                stage["total_ms"] += ms
                stage["max_ms"] = max(stage["max_ms"], ms)
            if usage:
                self.tokens["input"] += usage.get("input", 0)
                self.tokens["output"] += usage.get("output", 0)
            if browser_pages:
                self.sources["answers_with_browser_pages"] += 1

    def rated(self, rating: int, outcome: str):
        with self.lock:
            key = f"{'up' if rating > 0 else 'down'}:{outcome}"
            self.feedback[key] = self.feedback.get(key, 0) + 1

    def snapshot(self) -> dict:
        with self.lock:
            count = self.latency["count"]
            helpful = {o: n for o, n in self.outcomes.items() if o in ("reviewed", "excerpt")}
            return {
                "since": int(self.started),
                "answers": count,
                "outcomes": dict(self.outcomes),
                "answered_share": round(sum(helpful.values()) / count, 3) if count else None,
                "latency_ms": {**self.latency, "mean": round(self.latency["total_ms"] / count) if count else None},
                "stages_ms": {
                    name: {**s, "mean": round(s["total_ms"] / s["count"])} for name, s in self.stages.items()
                },
                "tokens": dict(self.tokens),
                "feedback": dict(self.feedback),
                "sources": dict(self.sources),
            }


metrics = Metrics()


def observe(events, scope: str, mode: str, hits: int, search_ms: int, browser_pages: bool, started: float):
    """Wrap the answer stream: add the request id to the final event, then log and count the result.

    `started` is when the request began; `search_ms` is the part spent finding passages.
    """
    rid = request_id.get()
    review_at = None
    outcome, model, usage, cited = "error", None, None, 0
    try:
        for line in events:
            if '"stage"' in line:
                review_at = time.perf_counter()
            elif '"done"' in line:
                done = json.loads(line)
                outcome = done.get("evaluation", "error")
                model, usage = done.get("model"), done.get("usage")
                cited = len(done.get("citations") or [])
                done["request_id"] = rid
                line = json.dumps(done, ensure_ascii=False) + "\n"
            yield line
    finally:
        end = time.perf_counter()
        total = int((end - started) * 1000)
        stages = {"search": search_ms}
        if review_at:
            stages["draft"] = int((review_at - started) * 1000) - search_ms
            stages["review"] = int((end - review_at) * 1000)
        else:
            stages["generate"] = total - search_ms
        metrics.answer(outcome, total, stages, usage, browser_pages)
        logger.info(
            "answer outcome=%s mode=%s scope=%s hits=%d cited=%d browser_pages=%s model=%s "
            "ms_total=%d %s tokens_in=%s tokens_out=%s",
            outcome, mode, scope, hits, cited, browser_pages, model or "-", total,
            " ".join(f"ms_{k}={v}" for k, v in stages.items()),
            (usage or {}).get("input", "-"), (usage or {}).get("output", "-"),
        )
