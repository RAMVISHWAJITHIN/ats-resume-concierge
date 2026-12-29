"""In-memory per-IP rate limiting. No accounts, no shared result cache."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request

from app.config import get_settings


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._poll_hits: dict[str, deque[float]] = defaultdict(deque)
        self._ai_hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        if request.client:
            return request.client.host
        return "unknown"

    def _prune(self, bucket: deque[float], window: float, now: float) -> None:
        while bucket and now - bucket[0] > window:
            bucket.popleft()

    def check(self, request: Request, *, ai: bool = False, poll: bool = False) -> None:
        settings = get_settings()
        ip = self._client_ip(request)
        now = time.time()
        with self._lock:
            if poll:
                polls = self._poll_hits[ip]
                self._prune(polls, 60, now)
                if len(polls) >= settings.rate_limit_poll_per_minute:
                    raise HTTPException(
                        status_code=429,
                        detail="Too many status checks. Please wait a moment and try again.",
                    )
                polls.append(now)
                return
            minute = self._hits[ip]
            self._prune(minute, 60, now)
            if len(minute) >= settings.rate_limit_per_minute:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait a minute and try again.",
                )
            minute.append(now)
            if ai:
                hour = self._ai_hits[ip]
                self._prune(hour, 3600, now)
                if len(hour) >= settings.rate_limit_ai_per_hour:
                    raise HTTPException(
                        status_code=429,
                        detail="AI processing limit reached for this hour. Please try later.",
                    )
                hour.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._poll_hits.clear()
            self._ai_hits.clear()


limiter = RateLimiter()
