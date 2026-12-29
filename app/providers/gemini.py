"""Gemini provider with retries, timeouts, model fallback, and usage logging.

Never logs document contents or API keys.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from app.config import get_settings
from app.providers.base import ModelUnavailable, ProviderNotConfigured

logger = logging.getLogger("ats_llm")

UNAVAILABLE_NOTICE = (
    "The configured Gemini model is unavailable. "
    "Results use evidence-preserving wording from your resume, without Gemini rewriting."
)
FALLBACK_NOTICE = (
    "The configured Gemini model was unavailable, so the fallback model was used."
)


def classify_model_error(exc: BaseException) -> str | None:
    """Return NOT_FOUND or UNAVAILABLE when the model itself cannot serve the request."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    status = str(getattr(exc, "status", "") or "")
    blob = f"{code} {status} {type(exc).__name__} {exc}".upper()
    if code == 404 or "404" in blob or "NOT_FOUND" in blob:
        return "NOT_FOUND"
    if code == 503 or "503" in blob or "UNAVAILABLE" in blob:
        return "UNAVAILABLE"
    return None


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
        self._primary_model = settings.model
        self._fallback_model = settings.gemini_fallback_model.strip()
        self._model = self._primary_model
        self._timeout = settings.gemini_timeout_seconds
        self._retries = settings.gemini_max_retries
        self.last_notice: str | None = None
        self.used_fallback = False

    def _clear_notice(self) -> None:
        self.last_notice = None
        self.used_fallback = False

    async def generate_json(self, *, system: str, user: str, schema_name: str) -> dict[str, Any]:
        from app.providers.base import ModelOutputError
        from app.providers.normalize import normalize_model_payload

        self._clear_notice()
        last_error: Exception | None = None
        for _attempt in range(2):
            text = await self._generate(system=system, user=user, json_mode=True, schema_name=schema_name)
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                last_error = exc
                continue
            try:
                return normalize_model_payload(schema_name, data)
            except ModelOutputError as exc:
                last_error = exc
                continue
        raise ModelOutputError("The model returned output this endpoint cannot use.") from last_error

    async def generate_text(self, *, system: str, user: str) -> str:
        self._clear_notice()
        return await self._generate(system=system, user=user, json_mode=False, schema_name="text")

    async def _generate(self, *, system: str, user: str, json_mode: bool, schema_name: str) -> str:
        try:
            return await self._generate_with_model(
                model=self._model,
                system=system,
                user=user,
                json_mode=json_mode,
                schema_name=schema_name,
            )
        except ModelUnavailable as primary_error:
            fallback = self._fallback_model
            if fallback and fallback != self._model:
                logger.warning(
                    json.dumps(
                        {
                            "event": "LLM_MODEL_FALLBACK",
                            "from_model": self._model,
                            "to_model": fallback,
                            "status": primary_error.status,
                        }
                    )
                )
                try:
                    result = await self._generate_with_model(
                        model=fallback,
                        system=system,
                        user=user,
                        json_mode=json_mode,
                        schema_name=schema_name,
                    )
                    self._model = fallback
                    self.used_fallback = True
                    self.last_notice = FALLBACK_NOTICE
                    return result
                except ModelUnavailable:
                    pass
            self.last_notice = UNAVAILABLE_NOTICE
            raise ModelUnavailable(
                UNAVAILABLE_NOTICE,
                status=primary_error.status,
                model=primary_error.model,
            ) from primary_error

    async def _generate_with_model(
        self,
        *,
        model: str,
        system: str,
        user: str,
        json_mode: bool,
        schema_name: str,
    ) -> str:
        last_error: Exception | None = None
        attempts = self._retries
        for attempt in range(1, attempts + 1):
            started = time.perf_counter()
            try:
                result = await asyncio.wait_for(
                    asyncio.to_thread(self._call, model, system, user, json_mode, schema_name),
                    timeout=self._timeout,
                )
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                logger.info(
                    json.dumps(
                        {
                            "event": "LLM_CALL",
                            "provider": self.name,
                            "model": model,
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
                status = classify_model_error(exc)
                last_error = exc
                logger.warning(
                    json.dumps(
                        {
                            "event": "LLM_RETRY",
                            "model": model,
                            "attempt": attempt,
                            "error_type": type(exc).__name__,
                            "status": status,
                        }
                    )
                )
                if status == "NOT_FOUND":
                    raise ModelUnavailable(
                        UNAVAILABLE_NOTICE,
                        status=status,
                        model=model,
                    ) from exc
                if status == "UNAVAILABLE" and attempt >= attempts:
                    raise ModelUnavailable(
                        UNAVAILABLE_NOTICE,
                        status=status,
                        model=model,
                    ) from exc
                await asyncio.sleep(min(2 * attempt, 6))
        raise RuntimeError("Gemini request failed after retries.") from last_error

    def _call(self, model: str, system: str, user: str, json_mode: bool, schema_name: str = "text") -> str:
        from google.genai import types

        from app.providers.schemas import schema_for

        config_kwargs: dict[str, Any] = {
            "system_instruction": system,
            "temperature": 0.2,
            "response_mime_type": "application/json" if json_mode else "text/plain",
        }
        schema = schema_for(schema_name) if json_mode else None
        if schema is not None:
            config_kwargs["response_schema"] = schema
        config = types.GenerateContentConfig(**config_kwargs)
        response = self._client.models.generate_content(
            model=model,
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
