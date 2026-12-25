import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)
SCRIPT = Path(__file__).with_name("ocr.swift")


def available() -> bool:
    return sys.platform == "darwin" and shutil.which("swift") is not None


def ocr(path: Path, page_numbers: list[int] | None = None) -> list[dict]:
    """Text of an image, or of the given PDF pages, as {page_number, text} dicts."""
    if not available():
        logger.warning("No OCR on this computer; skipped scanned content in %s", path.name)
        return []
    command = ["swift", str(SCRIPT), str(path.resolve()), *map(str, page_numbers or [])]
    done = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if done.returncode:
        raise RuntimeError(f"OCR failed for {path.name}")
    return [page for page in json.loads(done.stdout) if page["text"].strip()]
