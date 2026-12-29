"""Evidence-preserving tailoring used when Gemini is available, plus a deterministic fallback rewrite."""

from __future__ import annotations

import re
from typing import Any

from app.parsing.resume_parser import resume_to_markdown
from app.schemas import DiffChange, JobDescription, ResumeDocument, TailoredResume
from app.validation.claims import validate_claims

WEAK_PREFIXES = [
    (re.compile(r"^responsible for\s+", re.I), "Owned "),
    (re.compile(r"^worked on\s+", re.I), "Developed "),
    (re.compile(r"^helped with\s+", re.I), "Supported "),
    (re.compile(r"^helped\s+", re.I), "Supported "),
    (re.compile(r"^assisted with\s+", re.I), "Supported "),
]

VAGUE_REPLACEMENTS = {
    "hardworking": "",
    "team player": "",
    "results-driven": "",
    "self-motivated": "",
    "go-getter": "",
}


def _strengthen_bullet(bullet: str) -> str:
    updated = bullet.strip()
    for pattern, replacement in WEAK_PREFIXES:
        if pattern.search(updated):
            updated = pattern.sub(replacement, updated)
            break
    if updated and updated[0].islower():
        updated = updated[0].upper() + updated[1:]
    if updated and not updated.endswith("."):
        updated += "."
    return updated


def deterministic_tailor(resume: ResumeDocument, jd: JobDescription) -> TailoredResume:
    """Improve wording using only source evidence. Used as a safe baseline and as a fallback."""
    tailored = resume.model_copy(deep=True)
    changes: list[DiffChange] = []
    follow_ups: list[str] = []
    placeholders: list[str] = []

    evidenced = {skill.lower() for skill in resume.technical_skills}
    evidenced.update(token.lower() for token in re.findall(r"[A-Za-z][A-Za-z0-9+.#]+", resume.raw_text))

    # Reorder skills to surface JD-relevant skills the candidate already has.
    jd_skills = [req.text for req in jd.requirements if req.stated]
    prioritized = [skill for skill in tailored.technical_skills if skill.lower() in {s.lower() for s in jd_skills}]
    remainder = [skill for skill in tailored.technical_skills if skill not in prioritized]
    if prioritized and prioritized != tailored.technical_skills[: len(prioritized)]:
        original = ", ".join(resume.technical_skills)
        tailored.technical_skills = prioritized + remainder
        changes.append(
            DiffChange(
                id="skills-order",
                section="skills",
                original=original,
                revised=", ".join(tailored.technical_skills),
                rationale="Moved skills already present on the resume that match the job description forward.",
                evidence=prioritized,
            )
        )

    for job_index, job in enumerate(tailored.experience):
        new_bullets = []
        for bullet_index, bullet in enumerate(job.bullets):
            revised = _strengthen_bullet(bullet)
            new_bullets.append(revised)
            if revised != bullet:
                changes.append(
                    DiffChange(
                        id=f"exp-{job_index}-{bullet_index}",
                        section="experience",
                        original=bullet,
                        revised=revised,
                        rationale="Replaced a weak opener with a specific action verb without adding new claims.",
                        evidence=[bullet],
                    )
                )
            if not re.search(r"\d", bullet):
                follow_ups.append(
                    f"If you have a real metric for '{bullet[:80]}', share it and the bullet can use the X-Y-Z form."
                )
                placeholders.append("[optional: metric if known]")
        job.bullets = new_bullets

    if tailored.summary:
        cleaned = tailored.summary
        for phrase in VAGUE_REPLACEMENTS:
            cleaned = re.sub(rf"\b{re.escape(phrase)}\b,?\s*", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,")
        if cleaned != tailored.summary:
            changes.append(
                DiffChange(
                    id="summary-vague",
                    section="summary",
                    original=tailored.summary,
                    revised=cleaned,
                    rationale="Removed vague self-description that was not backed by a specific accomplishment.",
                    evidence=[tailored.summary],
                )
            )
            tailored.summary = cleaned

    markdown = resume_to_markdown(tailored)
    issues = validate_claims(resume, markdown)
    return TailoredResume(
        document=tailored,
        markdown=markdown,
        changes=changes,
        follow_up_questions=list(dict.fromkeys(follow_ups))[:8],
        placeholders=list(dict.fromkeys(placeholders))[:4],
        validation_issues=issues,
    )


def apply_model_tailor(resume: ResumeDocument, payload: dict[str, Any]) -> TailoredResume:
    tailored = resume.model_copy(deep=True)
    if isinstance(payload.get("summary"), str) and payload["summary"].strip():
        tailored.summary = payload["summary"].strip()
    if isinstance(payload.get("technical_skills"), list):
        source_skills = {s.lower() for s in resume.technical_skills}
        source_text = resume.raw_text.lower()
        kept = []
        for skill in payload["technical_skills"]:
            if isinstance(skill, str) and (skill.lower() in source_skills or skill.lower() in source_text):
                kept.append(skill)
        if kept:
            tailored.technical_skills = kept
    if isinstance(payload.get("experience"), list):
        for index, item in enumerate(payload["experience"]):
            if index >= len(tailored.experience) or not isinstance(item, dict):
                continue
            bullets = item.get("bullets")
            if isinstance(bullets, list):
                tailored.experience[index].bullets = [str(b) for b in bullets if str(b).strip()]
    raw_markdown = payload.get("markdown")
    markdown = raw_markdown if isinstance(raw_markdown, str) else resume_to_markdown(tailored)
    changes = []
    for index, change in enumerate(payload.get("changes") or []):
        if not isinstance(change, dict):
            continue
        changes.append(
            DiffChange(
                id=str(change.get("id") or f"chg-{index}"),
                section=str(change.get("section") or "resume"),
                original=str(change.get("original") or ""),
                revised=str(change.get("revised") or ""),
                rationale=str(change.get("rationale") or "Updated for clarity using source evidence."),
                evidence=[str(e) for e in change.get("evidence") or []],
            )
        )
    issues = validate_claims(resume, markdown)
    blocking = [issue for issue in issues if issue.severity == "block"]
    if blocking:
        # Fall back to the deterministic rewrite rather than shipping fabricated claims.
        fallback = deterministic_tailor(resume, JobDescription(raw_text=""))
        fallback.validation_issues = issues
        fallback.follow_up_questions = [
            str(q) for q in payload.get("follow_up_questions") or fallback.follow_up_questions
        ]
        return fallback
    return TailoredResume(
        document=tailored,
        markdown=markdown if markdown.endswith("\n") else markdown + "\n",
        changes=changes,
        follow_up_questions=[str(q) for q in payload.get("follow_up_questions") or []],
        placeholders=[str(p) for p in payload.get("placeholders") or []],
        validation_issues=issues,
    )
