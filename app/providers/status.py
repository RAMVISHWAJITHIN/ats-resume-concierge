"""Last AI provider outcome for health checks. Never stores secrets or resume text."""

from __future__ import annotations

from datetime import UTC, datetime

last_ai_error: str | None = None
last_ai_ok_at: str | None = None
last_ai_provider: str | None = None
last_ai_model: str | None = None


def record_ai_ok(provider: str, model: str) -> None:
    global last_ai_error, last_ai_ok_at, last_ai_provider, last_ai_model
    last_ai_error = None
    last_ai_ok_at = datetime.now(UTC).isoformat()
    last_ai_provider = provider
    last_ai_model = model


def record_ai_error(error_class: str) -> None:
    global last_ai_error
    last_ai_error = error_class


def reset_ai_status() -> None:
    global last_ai_error, last_ai_ok_at, last_ai_provider, last_ai_model
    last_ai_error = None
    last_ai_ok_at = None
    last_ai_provider = None
    last_ai_model = None


def health_fields() -> dict[str, str | None]:
    return {
        "last_ai_error": last_ai_error,
        "last_ai_ok_at": last_ai_ok_at,
    }
