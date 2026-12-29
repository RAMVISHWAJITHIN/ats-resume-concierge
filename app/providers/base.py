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
