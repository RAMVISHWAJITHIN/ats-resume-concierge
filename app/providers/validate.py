"""Pydantic checks for structured model output."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.providers.base import ModelOutputError


class FlexiblePayload(BaseModel):
    model_config = ConfigDict(extra="allow")


class SummaryPayload(FlexiblePayload):
    summary: str = Field(min_length=1)


class CoverLetterPayload(FlexiblePayload):
    cover_letter: str = Field(min_length=1)


class LinkedInPayload(FlexiblePayload):
    headline: str | None = None
    about: str | None = None


class ChatPayload(FlexiblePayload):
    answer: str = Field(min_length=1)


class InterviewPayload(FlexiblePayload):
    technical: list[Any] | None = None
    behavioral: list[Any] | None = None
    project: list[Any] | None = None
    role: list[Any] | None = None
    frameworks: list[Any] | None = None


class TailorPayload(FlexiblePayload):
    summary: str | None = None
    technical_skills: list[Any] | None = None
    experience: list[Any] | None = None
    projects: list[Any] | None = None


_MODELS: dict[str, type[BaseModel]] = {
    "summary": SummaryPayload,
    "cover_letter": CoverLetterPayload,
    "linkedin": LinkedInPayload,
    "chat": ChatPayload,
    "interview": InterviewPayload,
    "tailored_resume": TailorPayload,
    "enhance_bullets": TailorPayload,
}


def validate_structured_payload(schema_name: str, data: dict[str, Any]) -> dict[str, Any]:
    model = _MODELS.get(schema_name, FlexiblePayload)
    try:
        parsed = model.model_validate(data)
    except ValidationError as exc:
        raise ModelOutputError("The model returned output this endpoint cannot use.") from exc
    if schema_name == "interview":
        interview = parsed if isinstance(parsed, InterviewPayload) else InterviewPayload.model_validate(data)
        if not any(
            getattr(interview, key)
            for key in ("technical", "behavioral", "project", "role", "frameworks")
        ):
            raise ModelOutputError("The model returned no usable interview questions.")
    return data
