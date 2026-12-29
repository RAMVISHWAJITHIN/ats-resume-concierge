"""Temporary files with automatic cleanup. Resumes are not stored permanently."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path
from threading import Lock

from app.config import get_settings

_TEMP_DIR = Path(tempfile.gettempdir()) / "ats-resume-concierge"
_TEMP_DIR.mkdir(parents=True, exist_ok=True)
_LOCK = Lock()
_FILES: dict[str, float] = {}


def write_temp(data: bytes, suffix: str) -> Path:
    cleanup_temp()
    handle = tempfile.NamedTemporaryFile(prefix="arc-", suffix=suffix, dir=_TEMP_DIR, delete=False)
    handle.write(data)
    handle.close()
    path = Path(handle.name)
    with _LOCK:
        _FILES[str(path)] = time.time()
    return path


def cleanup_temp() -> int:
    ttl = get_settings().temp_ttl_seconds
    now = time.time()
    removed = 0
    with _LOCK:
        for path_str, created in list(_FILES.items()):
            path = Path(path_str)
            if now - created > ttl or not path.exists():
                if path.exists():
                    path.unlink()
                    removed += 1
                _FILES.pop(path_str, None)
        # Also sweep the directory for leftovers.
        if _TEMP_DIR.exists():
            for path in _TEMP_DIR.glob("arc-*"):
                age = now - path.stat().st_mtime
                if age > ttl:
                    path.unlink(missing_ok=True)
                    removed += 1
    return removed


def temp_file_count() -> int:
    cleanup_temp()
    if not _TEMP_DIR.exists():
        return 0
    return len(list(_TEMP_DIR.glob("arc-*")))
