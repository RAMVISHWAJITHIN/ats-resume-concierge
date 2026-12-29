"""Provider protocol so tests can mock the model only at this boundary."""

from __future__ import annotations

from typing import Any, Protocol


class LLMProvider(Protocol):
    name: str

    async def generate_json(
        self,
        *,
        system: str,
        user: str,
        schema_name: str,
    ) -> dict[str, Any]:
        ...

    async def generate_text(self, *, system: str, user: str) -> str:
        ...


class ProviderNotConfigured(RuntimeError):
    """Raised when Gemini is required but no API key is configured."""


class ModelOutputError(RuntimeError):
    """Raised when the model returns JSON the endpoint cannot use."""


class ModelUnavailable(RuntimeError):
    """Raised when the configured Gemini model returns 404 or 503 and no fallback works."""

    def __init__(self, message: str, *, status: str, model: str) -> None:
        super().__init__(message)
        self.status = status
        self.model = model
