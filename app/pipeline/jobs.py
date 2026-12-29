"""In-memory job tracker with TTL. Results are never shared across requests via cache."""

from __future__ import annotations

import time
import uuid
from threading import Lock
from typing import Any

from app.config import get_settings
from app.schemas import JobProgress


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, tuple[float, JobProgress]] = {}
        self._lock = Lock()

    def create(self) -> JobProgress:
        job = JobProgress(job_id=str(uuid.uuid4()), status="queued", stage="queued", percent=0, message="Queued")
        with self._lock:
            self._jobs[job.job_id] = (time.time(), job)
        return job

    def update(self, job_id: str, **kwargs: Any) -> JobProgress:
        with self._lock:
            created, job = self._jobs[job_id]
            data = job.model_dump()
            data.update(kwargs)
            updated = JobProgress.model_validate(data)
            self._jobs[job_id] = (created, updated)
            return updated

    def get(self, job_id: str) -> JobProgress | None:
        self.cleanup()
        with self._lock:
            item = self._jobs.get(job_id)
            return item[1] if item else None

    def cleanup(self) -> None:
        ttl = get_settings().job_ttl_seconds
        now = time.time()
        with self._lock:
            expired = [job_id for job_id, (created, _) in self._jobs.items() if now - created > ttl]
            for job_id in expired:
                self._jobs.pop(job_id, None)

    def reset(self) -> None:
        with self._lock:
            self._jobs.clear()


jobs = JobStore()
