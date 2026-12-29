"""Gemini provider with retries, timeouts, model fallback, and usage logging.

Never logs document contents or API keys.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from typing import Any

from app.config import get_settings
from app.providers.base import ModelUnavailable, ProviderNotConfigured
from app.providers.status import record_ai_error, record_ai_ok

logger = logging.getLogger("ats_llm")

UNAVAILABLE_NOTICE = (
    "The configured Gemini model is unavailable. "
    "Results use evidence-preserving wording from your resume, without Gemini rewriting."
)
FALLBACK_NOTICE = (
    "The configured Gemini model was unavailable, so the fallback model was used."
)
GROQ_NOTICE = "Gemini was unavailable, so the Groq fallback model was used."

RETRYABLE = {"UNAVAILABLE", "RATE_LIMIT", "TIMEOUT"}


def status_code_of(exc: BaseException) -> int | None:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if isinstance(code, int):
        return code
    if isinstance(code, str) and code.isdigit():
        return int(code)
    return None


def classify_model_error(exc: BaseException) -> str | None:
    """Return an error class when the model itself cannot serve the request."""
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return "TIMEOUT"
    code = status_code_of(exc)
    status = str(getattr(exc, "status", "") or "")
    blob = f"{code} {status} {type(exc).__name__} {exc}".upper()
    if code == 404 or "404" in blob or "NOT_FOUND" in blob:
        return "NOT_FOUND"
    if code == 429 or "429" in blob or "RESOURCE_EXHAUSTED" in blob or "RATE_LIMIT" in blob:
        return "RATE_LIMIT"
    if code == 503 or "503" in blob or "UNAVAILABLE" in blob:
        return "UNAVAILABLE"
    if "TIMEOUT" in blob or "TIMED OUT" in blob:
        return "TIMEOUT"
    return None


def retry_after_seconds(exc: BaseException) -> float | None:
    headers = getattr(exc, "headers", None)
    response = getattr(exc, "response", None)
    if headers is None and response is not None:
        headers = getattr(response, "headers", None)
    if not headers:
        return None
    raw = None
    try:
        raw = headers.get("Retry-After") or headers.get("retry-after")
    except Exception:
        raw = None
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return None


def backoff_seconds(attempt: int, retry_after: float | None = None) -> float:
    if retry_after is not None:
        return min(retry_after, 30.0)
    base = min(2 ** max(attempt - 1, 0), 8)
    return base + random.uniform(0, 0.4)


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
        fallback = settings.gemini_fallback_model.strip() or "gemini-flash-lite-latest"
        self._fallback_model = fallback
        self._model = self._primary_model
        self.model = self._primary_model
        self._timeout = settings.gemini_timeout_seconds
        self._retries = max(1, settings.gemini_max_retries)
        self.last_notice: str | None = None
        self.used_fallback = False

    def _clear_notice(self) -> None:
        self.last_notice = None
        self.used_fallback = False
        self._model = self._primary_model
        self.model = self._primary_model

    async def generate_json(self, *, system: str, user: str, schema_name: str) -> dict[str, Any]:
        from app.providers.base import ModelOutputError
        from app.providers.normalize import normalize_model_payload
        from app.providers.validate import validate_structured_payload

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
                normalized = normalize_model_payload(schema_name, data)
                return validate_structured_payload(schema_name, normalized)
            except ModelOutputError as exc:
                last_error = exc
                continue
        raise ModelOutputError("The model returned output this endpoint cannot use.") from last_error

    async def generate_text(self, *, system: str, user: str) -> str:
        self._clear_notice()
        return await self._generate(system=system, user=user, json_mode=False, schema_name="text")

    async def _generate(self, *, system: str, user: str, json_mode: bool, schema_name: str) -> str:
        try:
            result = await self._generate_with_model(
                model=self._primary_model,
                system=system,
                user=user,
                json_mode=json_mode,
                schema_name=schema_name,
            )
            self._model = self._primary_model
            self.model = self._primary_model
            record_ai_ok(self.name, self._primary_model)
            return result
        except ModelUnavailable as primary_error:
            fallback = self._fallback_model
            if fallback and fallback != self._primary_model:
                logger.warning(
                    json.dumps(
                        {
                            "event": "LLM_MODEL_FALLBACK",
                            "from_model": self._primary_model,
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
                    self.model = fallback
                    self.used_fallback = True
                    self.last_notice = FALLBACK_NOTICE
                    record_ai_ok(self.name, fallback)
                    return result
                except ModelUnavailable as fallback_error:
                    record_ai_error(fallback_error.status)
                    self.last_notice = UNAVAILABLE_NOTICE
                    raise ModelUnavailable(
                        UNAVAILABLE_NOTICE,
                        status=fallback_error.status,
                        model=fallback_error.model,
                    ) from fallback_error
            record_ai_error(primary_error.status)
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
                            "provider": self.name,
                            "model": model,
                            "attempt": attempt,
                            "status": status_code_of(exc) or status,
                            "error_class": status or type(exc).__name__,
                        }
                    )
                )
                if status == "NOT_FOUND":
                    raise ModelUnavailable(UNAVAILABLE_NOTICE, status=status, model=model) from exc
                if status in RETRYABLE and attempt < attempts:
                    await asyncio.sleep(backoff_seconds(attempt, retry_after_seconds(exc)))
                    continue
                if status in RETRYABLE:
                    raise ModelUnavailable(UNAVAILABLE_NOTICE, status=status, model=model) from exc
                if attempt < attempts:
                    await asyncio.sleep(backoff_seconds(attempt, retry_after_seconds(exc)))
                    continue
        raise ModelUnavailable(
            UNAVAILABLE_NOTICE,
            status=classify_model_error(last_error) if last_error else "UNAVAILABLE",
            model=model,
        ) from last_error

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


_provider: Any = None


def get_provider() -> Any:
    from app.providers.chain import get_chain_provider

    return get_chain_provider()


def reset_provider() -> None:
    from app.providers.chain import reset_chain_provider

    reset_chain_provider()
