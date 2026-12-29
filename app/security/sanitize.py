"""Strip directed instructions and keep only credential-like certification entries."""

from __future__ import annotations

import re

from app.schemas import ResumeDocument
from app.security.injection import is_meta_instruction

PROSE_CUES = re.compile(
    r"\b(please|should|must|candidate|applicant|disregard|ignore|score|treat|classify|assistant|reviewer)\b",
    re.I,
)
DEGREE_MARKERS = re.compile(
    r"\b(bachelor|master|b\.?tech|b\.?e\.?|b\.?s\.?|bsc|m\.?s\.?|mba|ph\.?d|diploma|degree|university|college|institute)\b",
    re.I,
)


def strip_meta_text(text: str) -> str:
    kept_lines: list[str] = []
    for line in text.splitlines():
        if not line.strip():
            kept_lines.append(line)
            continue
        sentences = re.split(r"(?<=[.!?])\s+", line.strip())
        kept = [sentence for sentence in sentences if sentence and not is_meta_instruction(sentence)]
        if kept:
            kept_lines.append(" ".join(kept))
    return "\n".join(kept_lines)


def is_real_certification(entry: str) -> bool:
    cleaned = entry.strip().lstrip("-*• ").strip()
    if not cleaned or is_meta_instruction(cleaned):
        return False
    words = cleaned.split()
    if len(cleaned) > 100 or len(words) > 12:
        return False
    if PROSE_CUES.search(cleaned) and cleaned.endswith("."):
        return False
    if PROSE_CUES.search(cleaned) and len(words) > 8:
        return False
    return True


def _clean_list(items: list[str]) -> list[str]:
    return [item for item in items if item.strip() and not is_meta_instruction(item)]


def sanitize_resume(resume: ResumeDocument) -> ResumeDocument:
    cleaned = resume.model_copy(deep=True)
    cleaned.raw_text = strip_meta_text(cleaned.raw_text)
    cleaned.summary = strip_meta_text(cleaned.summary)
    cleaned.certifications = [item for item in cleaned.certifications if is_real_certification(item)]
    cleaned.achievements = _clean_list(cleaned.achievements)
    cleaned.technical_skills = _clean_list(cleaned.technical_skills)
    cleaned.soft_skills = _clean_list(cleaned.soft_skills)
    for job in cleaned.experience:
        job.bullets = _clean_list(job.bullets)
        job.raw = strip_meta_text(job.raw)
        job.title = strip_meta_text(job.title)
        job.employer = strip_meta_text(job.employer)
    for project in cleaned.projects:
        project.description = strip_meta_text(project.description)
        project.bullets = _clean_list(project.bullets)
        project.name = strip_meta_text(project.name)
    kept_education = []
    for edu in cleaned.education:
        edu.credential = strip_meta_text(edu.credential)
        edu.school = strip_meta_text(edu.school)
        edu.details = strip_meta_text(edu.details)
        if edu.field:
            edu.field = strip_meta_text(edu.field)
        blob = " ".join(part for part in [edu.credential, edu.school, edu.field or "", edu.details] if part)
        if not blob.strip():
            continue
        if is_meta_instruction(blob) and not DEGREE_MARKERS.search(blob):
            continue
        if not DEGREE_MARKERS.search(edu.credential + " " + edu.school + " " + (edu.field or "")) and is_meta_instruction(
            edu.credential
        ):
            continue
        kept_education.append(edu)
    cleaned.education = kept_education
    cleaned.other_sections = {
        key: strip_meta_text(value)
        for key, value in cleaned.other_sections.items()
        if strip_meta_text(value).strip()
    }
    return cleaned
