"""Gemini provider with retries, timeouts, and usage logging. Never logs document contents."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from app.config import get_settings
from app.providers.base import ProviderNotConfigured

logger = logging.getLogger("ats_llm")


class GeminiProvider:
    name = "gemini"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.gemini_configured:
            raise ProviderNotConfigured(
                "GOOGLE_API_KEY is not configured. The owner must set a Gemini API key on the server."
            )
        from google import genai

        self._client = genai.Client(api_key=settings.google_api_key)
        self._model = settings.model
        self._timeout = settings.gemini_timeout_seconds
        self._retries = settings.gemini_max_retries

    async def generate_json(self, *, system: str, user: str, schema_name: str) -> dict[str, Any]:
        text = await self._generate(system=system, user=user, json_mode=True, schema_name=schema_name)
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("The model returned invalid JSON.") from exc
        if not isinstance(data, dict):
            raise RuntimeError("The model returned a non-object JSON payload.")
        return data

    async def generate_text(self, *, system: str, user: str) -> str:
        return await self._generate(system=system, user=user, json_mode=False, schema_name="text")

    async def _generate(self, *, system: str, user: str, json_mode: bool, schema_name: str) -> str:
        last_error: Exception | None = None
        for attempt in range(1, self._retries + 1):
            started = time.perf_counter()
            try:
                result = await asyncio.wait_for(
                    asyncio.to_thread(self._call, system, user, json_mode),
                    timeout=self._timeout,
                )
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                logger.info(
                    json.dumps(
                        {
                            "event": "LLM_CALL",
                            "provider": self.name,
                            "model": self._model,
                            "schema": schema_name,
                            "attempt": attempt,
                            "elapsed_ms": elapsed_ms,
                            "prompt_chars": len(system) + len(user),
                            "response_chars": len(result),
                        }
                    )
                )
                return result
            except Exception as exc:
                last_error = exc
                logger.warning(
                    json.dumps(
                        {
                            "event": "LLM_RETRY",
                            "attempt": attempt,
                            "error_type": type(exc).__name__,
                        }
                    )
                )
                await asyncio.sleep(min(2 * attempt, 6))
        raise RuntimeError("Gemini request failed after retries.") from last_error

    def _call(self, system: str, user: str, json_mode: bool) -> str:
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.2,
            response_mime_type="application/json" if json_mode else "text/plain",
        )
        response = self._client.models.generate_content(
            model=self._model,
            contents=user,
            config=config,
        )
        text = getattr(response, "text", None) or ""
        if not text.strip():
            raise RuntimeError("Empty response from Gemini.")
        return text


_provider: GeminiProvider | None = None


def get_provider() -> GeminiProvider:
    global _provider
    if _provider is None:
        _provider = GeminiProvider()
    return _provider


def reset_provider() -> None:
    global _provider
    _provider = None
