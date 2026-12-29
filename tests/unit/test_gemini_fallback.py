from __future__ import annotations

import pytest
from tests.conftest import EXPERIENCED, JD_BACKEND

from app.config import get_settings
from app.parsing.resume_parser import parse_resume_text
from app.pipeline.orchestrator import optimize_resume
from app.providers.base import ModelUnavailable
from app.providers.gemini import GeminiProvider, classify_model_error, reset_provider


class NotFoundError(Exception):
    code = 404
    status = "NOT_FOUND"


class UnavailableError(Exception):
    code = 503
    status = "UNAVAILABLE"


def test_default_model_is_flash_lite(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    get_settings.cache_clear()
    assert get_settings().model == "gemini-3.5-flash-lite"
    monkeypatch.delenv("GEMINI_FALLBACK_MODEL", raising=False)
    get_settings.cache_clear()
    assert get_settings().gemini_fallback_model == "gemini-flash-lite-latest"


def test_classify_not_found_and_unavailable() -> None:
    assert classify_model_error(NotFoundError("models/gemini-2.5-flash is no longer available")) == "NOT_FOUND"
    assert classify_model_error(UnavailableError("high demand")) == "UNAVAILABLE"
    assert classify_model_error(RuntimeError("boom")) is None


@pytest.mark.asyncio
async def test_provider_falls_back_to_configured_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash")
    get_settings.cache_clear()
    reset_provider()

    provider = GeminiProvider.__new__(GeminiProvider)
    provider._client = None
    provider._primary_model = "gemini-3.5-flash-lite"
    provider._fallback_model = "gemini-3.5-flash"
    provider._model = "gemini-3.5-flash-lite"
    provider._timeout = 5
    provider._retries = 1
    provider.last_notice = None
    provider.used_fallback = False

    def fake_call(model: str, system: str, user: str, json_mode: bool, schema_name: str = "text") -> str:
        if model == "gemini-3.5-flash-lite":
            raise NotFoundError("404 NOT_FOUND")
        return '{"ok": true}'

    provider._call = fake_call  # type: ignore[method-assign]
    result = await provider.generate_json(system="s", user="u", schema_name="test")
    assert result == {"ok": True}
    assert provider.used_fallback is True
    assert provider.last_notice is not None
    assert "fallback model" in provider.last_notice


@pytest.mark.asyncio
async def test_optimize_uses_deterministic_path_when_model_missing() -> None:
    class MissingModelProvider:
        name = "gemini"
        last_notice = None
        used_fallback = False

        async def generate_json(self, **kwargs):  # type: ignore[no-untyped-def]
            raise ModelUnavailable("unavailable", status="NOT_FOUND", model="gemini-3.5-flash-lite")

        async def generate_text(self, **kwargs):  # type: ignore[no-untyped-def]
            raise ModelUnavailable("unavailable", status="NOT_FOUND", model="gemini-3.5-flash-lite")

    resume = parse_resume_text(EXPERIENCED)
    result = await optimize_resume(
        resume=resume,
        jd_text=JD_BACKEND,
        provider=MissingModelProvider(),
    )
    assert result["llm_used"] is False
    assert result["optimized"]["markdown"]
    assert result["llm_notice"]
    assert "unavailable" in result["llm_notice"].lower()
    assert "40%" not in result["optimized"]["markdown"]
