"""Optional Groq fallback through the OpenAI-compatible chat completions API."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.config import get_settings
from app.providers.base import ModelOutputError, ModelUnavailable, ProviderNotConfigured
from app.providers.gemini import (
    UNAVAILABLE_NOTICE,
    backoff_seconds,
    classify_model_error,
    retry_after_seconds,
    status_code_of,
)
from app.providers.normalize import normalize_model_payload
from app.providers.status import record_ai_error, record_ai_ok
from app.providers.validate import validate_structured_payload

logger = logging.getLogger("ats_llm")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqProvider:
    name = "groq"

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        settings = get_settings()
        if not settings.groq_configured:
            raise ProviderNotConfigured("GROQ_API_KEY is not configured.")
        self._api_key = settings.groq_api_key
        self.model = settings.groq_model.strip() or "openai/gpt-oss-20b"
        self._timeout = settings.gemini_timeout_seconds
        self._retries = max(1, settings.gemini_max_retries)
        self._client = client
        self.last_notice: str | None = None
        self.used_fallback = True

    async def generate_json(self, *, system: str, user: str, schema_name: str) -> dict[str, Any]:
        text = await self._complete(system=system, user=user, json_mode=True)
        parsed = self._parse_json(text, schema_name)
        if parsed is not None:
            record_ai_ok(self.name, self.model)
            return parsed
        repair_user = (
            "The previous response was not valid JSON for this endpoint. "
            "Return only a corrected JSON object. Do not add facts.\n\n"
            f"Previous response:\n{text[:4000]}"
        )
        repaired = await self._complete(system=system, user=repair_user, json_mode=True)
        parsed = self._parse_json(repaired, schema_name)
        if parsed is None:
            raise ModelOutputError("The model returned output this endpoint cannot use.")
        record_ai_ok(self.name, self.model)
        return parsed

    async def generate_text(self, *, system: str, user: str) -> str:
        text = await self._complete(system=system, user=user, json_mode=False)
        record_ai_ok(self.name, self.model)
        return text

    def _parse_json(self, text: str, schema_name: str) -> dict[str, Any] | None:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            cleaned = cleaned.split("\n", 1)[-1]
            if cleaned.endswith("```"):
                cleaned = cleaned[: -3]
        try:
            data = json.loads(cleaned)
            normalized = normalize_model_payload(schema_name, data)
            return validate_structured_payload(schema_name, normalized)
        except (json.JSONDecodeError, ModelOutputError):
            return None

    async def _complete(self, *, system: str, user: str, json_mode: bool) -> str:
        last_error: Exception | None = None
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self._timeout)
        try:
            for attempt in range(1, self._retries + 1):
                try:
                    response = await client.post(GROQ_URL, headers=headers, json=payload)
                    if response.status_code >= 400:
                        error = httpx.HTTPStatusError(
                            f"Groq HTTP {response.status_code}",
                            request=response.request,
                            response=response,
                        )
                        raise error
                    data = response.json()
                    text = (
                        (((data.get("choices") or [{}])[0].get("message") or {}).get("content"))
                        or ""
                    )
                    if not str(text).strip():
                        raise RuntimeError("Empty response from Groq.")
                    logger.info(
                        json.dumps(
                            {
                                "event": "LLM_CALL",
                                "provider": self.name,
                                "model": self.model,
                                "attempt": attempt,
                                "status": response.status_code,
                            }
                        )
                    )
                    return str(text)
                except Exception as exc:
                    last_error = exc
                    status = classify_model_error(exc)
                    http_status = (
                        status_code_of(exc)
                        or getattr(getattr(exc, "response", None), "status_code", None)
                    )
                    if http_status in {401, 403}:
                        logger.warning(
                            json.dumps(
                                {
                                    "event": "groq auth error",
                                    "provider": self.name,
                                    "model": self.model,
                                    "status": http_status,
                                    "attempt": attempt,
                                }
                            )
                        )
                        record_ai_error("AUTH")
                        raise ModelUnavailable(UNAVAILABLE_NOTICE, status="AUTH", model=self.model) from exc
                    logger.warning(
                        json.dumps(
                            {
                                "event": "LLM_RETRY",
                                "provider": self.name,
                                "model": self.model,
                                "attempt": attempt,
                                "status": http_status or status,
                                "error_class": status or type(exc).__name__,
                            }
                        )
                    )
                    if status == "NOT_FOUND":
                        record_ai_error(status)
                        raise ModelUnavailable(UNAVAILABLE_NOTICE, status=status, model=self.model) from exc
                    if attempt < self._retries and (status in {"UNAVAILABLE", "RATE_LIMIT", "TIMEOUT"} or status is None):
                        import asyncio

                        await asyncio.sleep(backoff_seconds(attempt, retry_after_seconds(exc)))
                        continue
                    record_ai_error(status or type(exc).__name__)
                    raise ModelUnavailable(
                        UNAVAILABLE_NOTICE,
                        status=status or "UNAVAILABLE",
                        model=self.model,
                    ) from exc
        finally:
            if owns_client:
                await client.aclose()
        raise ModelUnavailable(UNAVAILABLE_NOTICE, status="UNAVAILABLE", model=self.model) from last_error
