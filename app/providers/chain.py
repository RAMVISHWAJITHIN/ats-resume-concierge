"""Provider chain: Gemini primary, Gemini fallback, optional Groq, then caller fallback."""

from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.providers.base import ModelUnavailable, ProviderNotConfigured
from app.providers.gemini import GROQ_NOTICE, GeminiProvider
from app.providers.groq import GroqProvider
from app.providers.status import record_ai_error

_chain: ChainProvider | None = None


class ChainProvider:
    def __init__(self, gemini: GeminiProvider | None, groq: GroqProvider | None) -> None:
        self._gemini = gemini
        self._groq = groq
        self.name = "gemini" if gemini else ("groq" if groq else "none")
        self.model = gemini.model if gemini else (groq.model if groq else "")
        self.last_notice: str | None = None
        self.used_fallback = False

    def _adopt(self, provider: GeminiProvider | GroqProvider, *, groq_used: bool = False) -> None:
        self.name = provider.name
        self.model = provider.model
        self.used_fallback = bool(getattr(provider, "used_fallback", False) or groq_used)
        self.last_notice = GROQ_NOTICE if groq_used else getattr(provider, "last_notice", None)

    async def generate_json(self, *, system: str, user: str, schema_name: str) -> dict[str, Any]:
        last_error: ModelUnavailable | None = None
        if self._gemini is not None:
            try:
                result = await self._gemini.generate_json(system=system, user=user, schema_name=schema_name)
                self._adopt(self._gemini)
                return result
            except ModelUnavailable as exc:
                last_error = exc
        if self._groq is not None:
            try:
                result = await self._groq.generate_json(system=system, user=user, schema_name=schema_name)
                self._adopt(self._groq, groq_used=True)
                return result
            except ModelUnavailable as exc:
                last_error = exc
        if last_error is not None:
            record_ai_error(last_error.status)
            raise last_error
        raise ProviderNotConfigured("No AI provider is configured.")

    async def generate_text(self, *, system: str, user: str) -> str:
        last_error: ModelUnavailable | None = None
        if self._gemini is not None:
            try:
                result = await self._gemini.generate_text(system=system, user=user)
                self._adopt(self._gemini)
                return result
            except ModelUnavailable as exc:
                last_error = exc
        if self._groq is not None:
            try:
                result = await self._groq.generate_text(system=system, user=user)
                self._adopt(self._groq, groq_used=True)
                return result
            except ModelUnavailable as exc:
                last_error = exc
        if last_error is not None:
            record_ai_error(last_error.status)
            raise last_error
        raise ProviderNotConfigured("No AI provider is configured.")


def provider_order() -> list[dict[str, str]]:
    settings = get_settings()
    order: list[dict[str, str]] = []
    if settings.gemini_configured:
        order.append({"name": "gemini", "model": settings.model})
        fallback = settings.gemini_fallback_model.strip() or "gemini-flash-lite-latest"
        if fallback != settings.model:
            order.append({"name": "gemini", "model": fallback})
    if settings.groq_configured:
        order.append({"name": "groq", "model": settings.groq_model.strip() or "openai/gpt-oss-20b"})
    return order


def get_chain_provider() -> ChainProvider:
    global _chain
    if _chain is None:
        settings = get_settings()
        gemini = GeminiProvider() if settings.gemini_configured else None
        groq = GroqProvider() if settings.groq_configured else None
        if gemini is None and groq is None:
            raise ProviderNotConfigured("No AI provider is configured.")
        _chain = ChainProvider(gemini, groq)
    return _chain


def reset_chain_provider() -> None:
    global _chain
    _chain = None
