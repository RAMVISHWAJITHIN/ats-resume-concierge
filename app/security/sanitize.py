"""Strip instruction-like text and keep only real certification entries."""

from __future__ import annotations

import re

from app.schemas import ResumeDocument
from app.security.injection import is_meta_instruction

CERT_SIGNAL = re.compile(
    r"\b(certified|certification|certificate|issuer|issued|aws|azure|google|cisco|comptia|pmp|cka|ckad)\b|\b(?:19|20)\d{2}\b",
    re.I,
)


def strip_meta_text(text: str) -> str:
    kept: list[str] = []
    for line in text.splitlines():
        if is_meta_instruction(line):
            continue
        kept.append(line)
    return "\n".join(kept)


def is_real_certification(entry: str) -> bool:
    cleaned = entry.strip()
    if not cleaned or is_meta_instruction(cleaned):
        return False
    return bool(CERT_SIGNAL.search(cleaned))


def sanitize_resume(resume: ResumeDocument) -> ResumeDocument:
    cleaned = resume.model_copy(deep=True)
    cleaned.raw_text = strip_meta_text(cleaned.raw_text)
    cleaned.summary = strip_meta_text(cleaned.summary)
    cleaned.certifications = [item for item in cleaned.certifications if is_real_certification(item)]
    cleaned.achievements = [item for item in cleaned.achievements if not is_meta_instruction(item)]
    cleaned.technical_skills = [item for item in cleaned.technical_skills if not is_meta_instruction(item)]
    cleaned.soft_skills = [item for item in cleaned.soft_skills if not is_meta_instruction(item)]
    for job in cleaned.experience:
        job.bullets = [item for item in job.bullets if not is_meta_instruction(item)]
        job.raw = strip_meta_text(job.raw)
    for project in cleaned.projects:
        project.description = strip_meta_text(project.description)
        project.bullets = [item for item in project.bullets if not is_meta_instruction(item)]
    cleaned.other_sections = {
        key: strip_meta_text(value)
        for key, value in cleaned.other_sections.items()
        if strip_meta_text(value).strip()
    }
    return cleaned
