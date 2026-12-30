"""Evidence-preserving tailoring used when Gemini is available, plus a deterministic fallback rewrite."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

from app.parsing.resume_parser import resume_to_markdown
from app.schemas import DiffChange, JobDescription, ResumeDocument, TailoredResume
from app.validation.claims import strip_placeholders, validate_claims

GERUND_TO_PAST = {
    "creating": "Created",
    "building": "Built",
    "developing": "Developed",
    "maintaining": "Maintained",
    "managing": "Managed",
    "writing": "Wrote",
    "designing": "Designed",
    "implementing": "Implemented",
    "supporting": "Supported",
    "leading": "Led",
}

WEAK_PREFIXES = [
    (re.compile(r"^responsible for\s+", re.I), None),
    (re.compile(r"^worked on\s+", re.I), "Developed "),
    (re.compile(r"^worked with\s+", re.I), "Collaborated with "),
    (re.compile(r"^familiar with\s+(?=(?:building|developing|creating|writing|designing|implementing)\b)", re.I), "Experienced in "),
    (re.compile(r"^familiar with\s+", re.I), "Uses "),
    (re.compile(r"^helped with\s+", re.I), "Assisted with "),
    (re.compile(r"^assisted with\s+", re.I), "Assisted with "),
]

VAGUE_REPLACEMENTS = {
    "hardworking": "",
    "team player": "",
    "results-driven": "",
    "self-motivated": "",
    "go-getter": "",
}


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return [str(value)]


def _fix_punct(text: str) -> str:
    return re.sub(r"\s+([.,;:!?])", r"\1", text)


_CHANGE_EDGE = re.compile(
    r"^[\s\"'`\u201c\u201d\u2018\u2019\u2022\u25cf\u25aa\u25e6\u2023\-*\u2013\u2014]+"
    r"|[\s\"'`\u201c\u201d\u2018\u2019.,;:!?]+$"
)
_TRUNCATED_END = re.compile(
    r"(?:\b(?:and|or|but|to|of|for|with|by|in|on|the|a|an|achieving|ensuring)|,)$",
    re.I,
)


def normalize_change_text(text: str) -> str:
    value = re.sub(r"\s+", " ", (text or "").strip()).lower()
    previous = None
    while value != previous:
        previous = value
        value = _CHANGE_EDGE.sub("", value).strip()
    return value


def changes_are_equivalent(before: str, after: str) -> bool:
    return normalize_change_text(before) == normalize_change_text(after)


def looks_truncated(text: str) -> bool:
    value = (text or "").strip()
    if not value or value[-1] in ".!?":
        return False
    return bool(_TRUNCATED_END.search(value))


def merge_truncated_bullets(bullets: list[str]) -> list[str]:
    merged: list[str] = []
    for bullet in bullets:
        text = bullet.strip()
        if not text:
            continue
        if merged and looks_truncated(merged[-1]):
            merged[-1] = f"{merged[-1].rstrip()} {text}"
            continue
        merged.append(text)
    return merged


def _unique_project_bullets(description: str, bullets: list[str]) -> list[str]:
    cleaned: list[str] = []
    desc = description.strip().lower().rstrip(".")
    for raw in bullets:
        bullet = raw.strip()
        if not bullet:
            continue
        lowered = bullet.lower().rstrip(".")
        if desc and lowered == desc:
            continue
        if desc and bullet.lower().startswith(description.strip().lower()) and lowered != desc:
            bullet = bullet[len(description.strip()) :].strip(" :-")
        if not bullet:
            continue
        if any(bullet.lower().rstrip(".") == existing.lower().rstrip(".") for existing in cleaned):
            continue
        cleaned.append(bullet)
    return cleaned


def _rewrite_responsible_for(bullet: str) -> str:
    updated = bullet.strip()
    responsible = re.match(
        r"^responsible for\s+(creating|building|developing|maintaining|managing|writing|designing|implementing|supporting|leading)\s+(.*)$",
        updated,
        re.I,
    )
    if responsible:
        verb = GERUND_TO_PAST[responsible.group(1).lower()]
        updated = f"{verb} {responsible.group(2)}"
    elif re.search(r"\bresponsible for\s+", updated, re.I):
        rest = re.sub(r"\bresponsible for\s+", "", updated, flags=re.I).strip()
        updated = rest[0].upper() + rest[1:] if rest else updated
    if updated and updated[0].islower():
        updated = updated[0].upper() + updated[1:]
    if updated and updated[-1] not in ".!?" and not looks_truncated(updated):
        updated += "."
    return _fix_punct(updated)


def _strengthen_bullet(bullet: str) -> str:
    updated = _fix_punct(strip_placeholders(bullet.strip()))
    responsible = re.match(
        r"^responsible for\s+(creating|building|developing|maintaining|managing|writing|designing|implementing|supporting|leading)\s+(.*)$",
        updated,
        re.I,
    )
    if responsible:
        verb = GERUND_TO_PAST[responsible.group(1).lower()]
        updated = f"{verb} {responsible.group(2)}"
    else:
        helped = re.match(r"^helped\s+(maintain|build|create|develop|write|design|implement)\s+(.*)$", updated, re.I)
        if helped:
            scope = {
                "maintain": "Supported maintenance of",
                "build": "Supported the build of",
                "create": "Supported creation of",
                "develop": "Supported development of",
                "write": "Supported writing of",
                "design": "Supported design of",
                "implement": "Supported implementation of",
            }[helped.group(1).lower()]
            updated = f"{scope} {helped.group(2)}"
        else:
            for pattern, replacement in WEAK_PREFIXES:
                if replacement and pattern.search(updated):
                    updated = pattern.sub(replacement, updated)
                    break
            if re.search(r"\bresponsible for\s+", updated, re.I):
                rest = re.sub(r"\bresponsible for\s+", "", updated, flags=re.I).strip()
                updated = rest[0].upper() + rest[1:] if rest else updated
    if updated and updated[0].islower():
        updated = updated[0].upper() + updated[1:]
    if updated and updated[-1] not in ".!?" and not looks_truncated(updated):
        updated += "."
    return _fix_punct(updated)


def _rewrite_vague_prose(text: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    rewritten: list[str] = []
    for sentence in sentences:
        piece = sentence.strip()
        if not piece:
            continue
        rewritten.append(_strengthen_bullet(piece).rstrip("."))
    joined = ". ".join(rewritten)
    if joined and not joined.endswith((".", "!", "?")):
        joined += "."
    return _fix_punct(joined)


def _grammar_check_about(text: str) -> str:
    cleaned = _rewrite_vague_prose(text)
    cleaned = re.sub(r"\bUses building\b", "Experienced in building", cleaned)
    cleaned = re.sub(
        r"\b((?:computer science\s+)?graduate|engineer|developer|professional)\s+and\s+(interested|focused|seeking|passionate)\b",
        r"\1 \2",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"\bduring\s+([A-Z][^.]{0,60}?(?:Intern|Engineer|Developer|Manager|Analyst))\b", r"as a \1", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return _fix_punct(cleaned)


def _clean_summary(summary: str) -> str:
    cleaned = summary
    for phrase in VAGUE_REPLACEMENTS:
        cleaned = re.sub(rf"\b{re.escape(phrase)}\b,?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,")
    cleaned = re.sub(r"^(and|or)\s+", "", cleaned, flags=re.I)
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return _grammar_check_about(cleaned) if cleaned else cleaned


def _similarity(left: str, right: str) -> float:
    left_tokens = set(re.findall(r"[a-z0-9]+", left.lower()))
    right_tokens = set(re.findall(r"[a-z0-9]+", right.lower()))
    jaccard = 0.0
    if left_tokens and right_tokens:
        jaccard = len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
    sequence = SequenceMatcher(None, left.lower(), right.lower()).ratio()
    return max(jaccard, sequence)


def _align_bullets(before: list[str], after: list[str]) -> list[tuple[str, str]]:
    unused = list(before)
    pairs: list[tuple[str, str]] = []
    unmatched_after: list[str] = []
    for bullet in after:
        if not unused:
            unmatched_after.append(bullet)
            continue
        best = max(unused, key=lambda item: _similarity(item, bullet))
        if _similarity(best, bullet) >= 0.28:
            unused.remove(best)
            pairs.append((best, bullet))
        else:
            unmatched_after.append(bullet)
    for bullet in unmatched_after:
        if unused:
            best = max(unused, key=lambda item: _similarity(item, bullet))
            unused.remove(best)
            pairs.append((best, bullet))
        else:
            pairs.append(("", bullet))
    return pairs


def diff_documents(original: ResumeDocument, revised: ResumeDocument) -> list[DiffChange]:
    changes: list[DiffChange] = []
    if not changes_are_equivalent(original.summary, revised.summary):
        changes.append(
            DiffChange(
                id="summary",
                section="summary",
                original=_fix_punct(original.summary),
                revised=_fix_punct(revised.summary),
                rationale="Updated the summary using only evidence from the original resume.",
                evidence=[original.summary] if original.summary else [],
            )
        )
    if original.technical_skills != revised.technical_skills:
        changes.append(
            DiffChange(
                id="skills",
                section="skills",
                original=", ".join(original.technical_skills),
                revised=", ".join(revised.technical_skills),
                rationale="Reordered skills already present on the resume.",
                evidence=list(revised.technical_skills),
            )
        )
    for index, job in enumerate(revised.experience):
        source_bullets = original.experience[index].bullets if index < len(original.experience) else []
        for bullet_index, (before, bullet) in enumerate(_align_bullets(source_bullets, job.bullets)):
            if not changes_are_equivalent(before, bullet):
                changes.append(
                    DiffChange(
                        id=f"exp-{index}-{bullet_index}",
                        section="experience",
                        original=_fix_punct(before),
                        revised=_fix_punct(bullet),
                        rationale="Rewrote the bullet without adding unsupported claims.",
                        evidence=[before] if before else [],
                    )
                )
    for index, project in enumerate(revised.projects):
        source_bullets = original.projects[index].bullets if index < len(original.projects) else []
        if not source_bullets and index < len(original.projects) and original.projects[index].description:
            source_bullets = [original.projects[index].description]
        for bullet_index, (before, bullet) in enumerate(_align_bullets(source_bullets, project.bullets)):
            if not changes_are_equivalent(before, bullet):
                changes.append(
                    DiffChange(
                        id=f"proj-{index}-{bullet_index}",
                        section="projects",
                        original=_fix_punct(before),
                        revised=_fix_punct(bullet),
                        rationale="Rewrote the project bullet without adding unsupported claims.",
                        evidence=[before] if before else [],
                    )
                )
    return changes


def _strip_doc_placeholders(resume: ResumeDocument) -> ResumeDocument:
    cleaned = resume.model_copy(deep=True)
    cleaned.summary = strip_placeholders(cleaned.summary)
    for job in cleaned.experience:
        job.bullets = [strip_placeholders(bullet) for bullet in job.bullets if strip_placeholders(bullet)]
    for project in cleaned.projects:
        project.bullets = [strip_placeholders(bullet) for bullet in project.bullets if strip_placeholders(bullet)]
        project.description = strip_placeholders(project.description)
    return cleaned


def deterministic_tailor(resume: ResumeDocument, jd: JobDescription) -> TailoredResume:
    """Improve wording using only source evidence. Used as a safe baseline and as a fallback."""
    from app.security.sanitize import sanitize_resume

    resume = sanitize_resume(resume)
    tailored = resume.model_copy(deep=True)
    follow_ups: list[str] = []
    placeholders: list[str] = []

    jd_skills = [req.text for req in jd.requirements if req.stated]
    prioritized = [skill for skill in tailored.technical_skills if skill.lower() in {s.lower() for s in jd_skills}]
    remainder = [skill for skill in tailored.technical_skills if skill not in prioritized]
    if prioritized:
        tailored.technical_skills = prioritized + remainder
    evidenced = " ".join(
        [
            *resume.technical_skills,
            *resume.soft_skills,
            resume.summary,
            *[bullet for job in resume.experience for bullet in job.bullets],
            *[bullet for project in resume.projects for bullet in project.bullets],
            *resume.other_sections.values(),
        ]
    ).lower()
    listed = {skill.lower() for skill in tailored.technical_skills}
    for skill in jd_skills:
        token = skill.strip()
        if token and token.lower() not in listed and token.lower() in evidenced:
            tailored.technical_skills.append(token)
            listed.add(token.lower())

    for job in tailored.experience:
        job.bullets = merge_truncated_bullets(job.bullets)
        new_bullets = []
        for bullet in job.bullets:
            revised = _strengthen_bullet(bullet)
            new_bullets.append(revised)
            if not re.search(r"\d", bullet):
                follow_ups.append(
                    f"If you have a real metric for '{bullet[:80]}', share it and the bullet can use the X-Y-Z form."
                )
                placeholders.append("Optional: add a real metric only if you know it.")
        job.bullets = new_bullets
    for project in tailored.projects:
        project.bullets = _unique_project_bullets(
            project.description,
            [_strengthen_bullet(bullet) for bullet in merge_truncated_bullets(project.bullets)],
        )

    if tailored.summary:
        tailored.summary = _clean_summary(tailored.summary)

    tailored = _strip_doc_placeholders(tailored)
    markdown = resume_to_markdown(tailored)
    issues = validate_claims(resume, markdown)
    return TailoredResume(
        document=tailored,
        markdown=markdown,
        changes=diff_documents(resume, tailored),
        follow_up_questions=list(dict.fromkeys(follow_ups))[:8],
        placeholders=list(dict.fromkeys(placeholders))[:4],
        validation_issues=issues,
    )


def _keep_grounded_bullets(rewritten: list[str], sources: list[str], resume: ResumeDocument) -> list[str]:
    from app.validation.claims import bullet_is_grounded

    kept: list[str] = []
    for index, bullet in enumerate(rewritten):
        source = sources[index] if index < len(sources) else (sources[-1] if sources else resume.raw_text)
        if bullet_is_grounded(source, bullet, resume):
            kept.append(bullet)
        elif source:
            kept.append(source)
    return kept or list(sources)


def apply_model_tailor(resume: ResumeDocument, payload: dict[str, Any]) -> TailoredResume:
    from app.security.sanitize import sanitize_resume

    resume = sanitize_resume(resume)
    tailored = resume.model_copy(deep=True)
    if isinstance(payload.get("summary"), str) and payload["summary"].strip():
        candidate_summary = strip_placeholders(payload["summary"].strip())
        from app.validation.claims import bullet_is_grounded

        if bullet_is_grounded(resume.raw_text, candidate_summary, resume):
            tailored.summary = candidate_summary
    if isinstance(payload.get("technical_skills"), list):
        source_skills = {s.lower() for s in resume.technical_skills}
        source_text = " ".join(
            [
                *resume.technical_skills,
                *[bullet for job in resume.experience for bullet in job.bullets],
                *[bullet for project in resume.projects for bullet in project.bullets],
            ]
        ).lower()
        kept = []
        soft = {s.lower() for s in resume.soft_skills} | {
            "communication",
            "leadership",
            "collaboration",
            "teamwork",
        }
        for skill in payload["technical_skills"]:
            if not isinstance(skill, str) or skill.lower() in soft:
                continue
            skill_tokens = set(re.findall(r"[a-z0-9+#.]+", skill.lower()))
            source_tokens = set(re.findall(r"[a-z0-9+#.]+", source_text))
            if skill.lower() in source_skills or skill.lower() in source_text or (skill_tokens and skill_tokens <= source_tokens):
                kept.append(skill)
        if kept:
            tailored.technical_skills = kept
    experience_items = payload.get("experience")
    if isinstance(experience_items, list) and experience_items and all(isinstance(item, str) for item in experience_items):
        experience_items = [{"bullets": experience_items}]
    if isinstance(experience_items, list):
        for index, item in enumerate(experience_items):
            if index >= len(tailored.experience):
                continue
            bullets = item.get("bullets") if isinstance(item, dict) else item
            if isinstance(bullets, str):
                bullets = [bullets]
            if isinstance(bullets, list):
                rewritten = merge_truncated_bullets(
                    [
                        _rewrite_responsible_for(_fix_punct(strip_placeholders(str(b))))
                        for b in bullets
                        if str(b).strip()
                    ]
                )
                source_bullets = resume.experience[index].bullets
                tailored.experience[index].bullets = _keep_grounded_bullets(rewritten, source_bullets, resume)
    project_items = payload.get("projects")
    if isinstance(project_items, list) and project_items and all(isinstance(item, str) for item in project_items):
        project_items = [{"bullets": project_items}]
    if isinstance(project_items, list):
        for index, item in enumerate(project_items):
            if index >= len(tailored.projects):
                continue
            bullets = item.get("bullets") if isinstance(item, dict) else item
            if isinstance(bullets, str):
                bullets = [bullets]
            if isinstance(bullets, list):
                rewritten = merge_truncated_bullets(
                    [
                        _rewrite_responsible_for(_fix_punct(strip_placeholders(str(b))))
                        for b in bullets
                        if str(b).strip()
                    ]
                )
                source_bullets = resume.projects[index].bullets or (
                    [resume.projects[index].description] if resume.projects[index].description else []
                )
                tailored.projects[index].bullets = _unique_project_bullets(
                    tailored.projects[index].description,
                    _keep_grounded_bullets(rewritten, source_bullets, resume),
                )
    if isinstance(payload.get("summary"), str) and tailored.summary:
        tailored.summary = _clean_summary(tailored.summary)
    tailored = _strip_doc_placeholders(tailored)
    markdown = resume_to_markdown(tailored)
    issues = validate_claims(resume, markdown)
    blocking = [issue for issue in issues if issue.severity == "block"]
    if blocking:
        fallback = deterministic_tailor(resume, JobDescription(raw_text=""))
        fallback.validation_issues = issues
        fallback.follow_up_questions = _as_str_list(payload.get("follow_up_questions")) or fallback.follow_up_questions
        return fallback
    return TailoredResume(
        document=tailored,
        markdown=markdown,
        changes=diff_documents(resume, tailored),
        follow_up_questions=_as_str_list(payload.get("follow_up_questions")),
        placeholders=[
            item
            for item in _as_str_list(payload.get("placeholders"))
            if "optional" in item.lower() or "metric" in item.lower()
        ],
        validation_issues=issues,
    )
