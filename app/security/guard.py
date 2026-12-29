"""Shared request guards so every input path uses the same checkpoint."""

from __future__ import annotations

from fastapi import HTTPException

from app.parsing.resume_parser import resume_to_markdown
from app.schemas import ResumeDocument
from app.security.checkpoint import security_checkpoint
from app.security.injection import detect_injection

FRIENDLY_REJECTION = (
    "This request was rejected because the text tries to override the assistant's instructions. "
    "Remove that wording and try again."
)


def guard_text(text: str) -> str:
    result = security_checkpoint(text or "")
    if result["status"] == "SECURITY_EVENT":
        raise HTTPException(status_code=400, detail=FRIENDLY_REJECTION)
    if result["status"] == "WARNING" and not result["clean_text"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return result["clean_text"] or text


def guard_resume(resume: ResumeDocument) -> ResumeDocument:
    blob = "\n".join(
        part
        for part in [resume.raw_text, resume_to_markdown(resume), *resume.certifications, resume.summary]
        if part
    )
    guard_text(blob)
    cleaned = resume.model_copy(deep=True)
    cleaned.raw_text = strip_flagged_sentences(cleaned.raw_text)
    cleaned.summary = strip_flagged_sentences(cleaned.summary)
    cleaned.certifications = [
        item for item in cleaned.certifications if not detect_injection(item).blocked
    ]
    return cleaned


def evidence_without_injection(text: str) -> str:
    """Drop lines that contain injection patterns so they cannot count as skill evidence."""
    kept: list[str] = []
    for line in text.splitlines():
        if detect_injection(line).blocked:
            continue
        kept.append(line)
    return "\n".join(kept)


def strip_flagged_sentences(text: str) -> str:
    return evidence_without_injection(text)
