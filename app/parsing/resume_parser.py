"""Parse resume text into a structured intermediate representation."""

from __future__ import annotations

import hashlib
import re

from app.parsing.extract import ExtractionResult
from app.schemas import (
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ProjectItem,
    ResumeDocument,
)
from app.security.pii import EMAIL_RE, PHONE_RE
from app.security.sanitize import is_real_certification, sanitize_resume, strip_meta_text

SECTION_ALIASES = {
    "summary": ["summary", "professional summary", "profile", "objective", "about"],
    "skills": ["skills", "technical skills", "core competencies", "technologies", "tech stack"],
    "experience": [
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "work history",
    ],
    "projects": ["projects", "personal projects", "selected projects"],
    "education": ["education", "academic background"],
    "certifications": ["certifications", "certificates", "licenses"],
    "achievements": ["achievements", "awards", "honors", "accomplishments"],
}

SOFT_SKILLS = {
    "communication",
    "leadership",
    "collaboration",
    "teamwork",
    "problem solving",
    "mentoring",
    "stakeholder management",
    "time management",
    "adaptability",
}

DATE_RE = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4})"
    r"\s*[-\u2013\u2014to]+\s*"
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4}|Present|Current)",
    re.I,
)
BULLET_RE = re.compile(r"^\s*(?:[-*•●▪]|\d+[.)])\s+(.*)$")
LINK_RE = re.compile(r"https?://[^\s]+|(?:linkedin|github)\.com/[^\s]+", re.I)


def _normalize_heading(line: str) -> str:
    return re.sub(r"[^a-z ]", "", line.lower()).strip()


def _canonical_section(line: str) -> str | None:
    heading = _normalize_heading(line)
    if not heading or len(heading) > 40:
        return None
    for canonical, aliases in SECTION_ALIASES.items():
        if heading in aliases:
            return canonical
    return None


def _split_sections(text: str) -> tuple[str, dict[str, str], list[str]]:
    lines = text.splitlines()
    preamble: list[str] = []
    sections: dict[str, list[str]] = {}
    duplicates: list[str] = []
    current: str | None = None
    seen: set[str] = set()

    for line in lines:
        canonical = _canonical_section(line)
        if canonical:
            if canonical in seen:
                duplicates.append(canonical)
            seen.add(canonical)
            current = canonical
            sections.setdefault(canonical, [])
            continue
        if current is None:
            preamble.append(line)
        else:
            sections[current].append(line)

    joined = {key: "\n".join(value).strip() for key, value in sections.items()}
    return "\n".join(preamble).strip(), joined, duplicates


def _parse_contact(preamble: str, full_text: str) -> ContactInfo:
    blob = preamble or "\n".join(full_text.splitlines()[:8])
    email_match = EMAIL_RE.search(full_text)
    phone_match = PHONE_RE.search(full_text)
    links = LINK_RE.findall(full_text)
    name = None
    for line in blob.splitlines():
        stripped = line.strip()
        if stripped and not EMAIL_RE.search(stripped) and not PHONE_RE.search(stripped):
            if len(stripped.split()) <= 6 and not _canonical_section(stripped):
                name = stripped
                break
    location = None
    loc_match = re.search(r"\b([A-Z][a-zA-Z .]+,\s*[A-Z]{2}|[A-Z][a-zA-Z .]+,\s*[A-Z][a-zA-Z ]+)\b", blob)
    if loc_match:
        location = loc_match.group(1)
    return ContactInfo(
        name=name,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0) if phone_match else None,
        location=location,
        links=list(dict.fromkeys(links)),
    )


def _split_skills(block: str) -> tuple[list[str], list[str]]:
    raw_parts = re.split(r"[,|\n•;/]", block)
    technical: list[str] = []
    soft: list[str] = []
    for part in raw_parts:
        skill = re.sub(r"\s+", " ", part).strip(" -:\t")
        if not skill or len(skill) > 40:
            continue
        if skill.lower() in SOFT_SKILLS:
            soft.append(skill)
        else:
            technical.append(skill)
    return list(dict.fromkeys(technical)), list(dict.fromkeys(soft))


_TITLE_HINTS = {
    "intern",
    "engineer",
    "developer",
    "manager",
    "analyst",
    "designer",
    "consultant",
    "specialist",
    "lead",
    "director",
    "coordinator",
}


def _strip_trailing_location(value: str) -> str:
    match = re.search(
        r"^(.*\S)\s+((?:[A-Z][\w.-]+\s+)?[A-Z][\w.-]+),\s*([A-Z]{2}|[A-Z][\w.-]+)$",
        value.strip(),
    )
    if not match:
        return value.strip()
    head, city, _region = match.group(1), match.group(2), match.group(3)
    city_parts = city.split()
    if city_parts[0].lower() in _TITLE_HINTS and len(city_parts) > 1:
        return f"{head} {' '.join(city_parts[:-1])}".strip(" -|,")
    if city_parts[0].lower() in _TITLE_HINTS:
        return value.strip()
    return head.strip(" -|,")


def _parse_experience(block: str) -> list[ExperienceItem]:
    if not block.strip():
        return []
    chunks: list[list[str]] = []
    current: list[str] = []
    current_has_date = False
    for line in block.splitlines():
        date_here = bool(DATE_RE.search(line))
        looks_like_header = bool(line.strip()) and not BULLET_RE.match(line) and not date_here
        if current and date_here and current_has_date:
            chunks.append(current)
            current = [line]
            current_has_date = True
            continue
        if current and looks_like_header and current_has_date and not DATE_RE.search(current[0]):
            # A new role title after a completed dated role.
            if any(BULLET_RE.match(item) or item.strip() for item in current[1:]):
                chunks.append(current)
                current = [line]
                current_has_date = False
                continue
        current.append(line)
        current_has_date = current_has_date or date_here
    if current:
        chunks.append(current)

    items: list[ExperienceItem] = []
    for chunk in chunks:
        text = "\n".join(chunk).strip()
        if not text:
            continue
        header = chunk[0].strip()
        dates = DATE_RE.search(text)
        bullets = []
        body_lines = []
        for line in chunk[1:]:
            bullet = BULLET_RE.match(line)
            if bullet:
                bullets.append(bullet.group(1).strip())
            elif line.strip():
                body_lines.append(line.strip())
        title = header
        employer = ""
        if " at " in header.lower():
            parts = re.split(r"\s+at\s+", header, flags=re.I)
            title, employer = parts[0].strip(), parts[-1].strip()
        elif "|" in header:
            parts = [p.strip() for p in header.split("|")]
            title, employer = parts[0], parts[1] if len(parts) > 1 else ""
        elif "," in header and not DATE_RE.search(header):
            parts = [p.strip() for p in header.split(",", 1)]
            title, employer = parts[0], parts[1]
        if not employer and DATE_RE.search(header) and body_lines:
            candidate = body_lines[0]
            date_only = bool(DATE_RE.search(candidate)) and not DATE_RE.sub("", candidate).strip(" -|,")
            if not date_only:
                employer = DATE_RE.sub("", header).strip(" -|,")
                title = _strip_trailing_location(candidate)
                body_lines = body_lines[1:]
        items.append(
            ExperienceItem(
                title=DATE_RE.sub("", title).strip(" -|,"),
                employer=DATE_RE.sub("", employer).strip(" -|,"),
                start=dates.group(1) if dates else None,
                end=dates.group(2) if dates else None,
                bullets=bullets or body_lines,
                raw=text,
            )
        )
    return items


def _normalize_project_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower().rstrip(".")


def _dedupe_projects(projects: list[ProjectItem]) -> list[ProjectItem]:
    cleaned: list[ProjectItem] = []
    for project in projects:
        description = _normalize_project_text(project.description)
        bullets: list[str] = []
        for bullet in project.bullets:
            lowered = _normalize_project_text(bullet)
            if description and lowered == description:
                continue
            if any(lowered == _normalize_project_text(existing) for existing in bullets):
                continue
            bullets.append(bullet)
        project.bullets = bullets
        cleaned.append(project)
    return cleaned


def _parse_projects(block: str) -> list[ProjectItem]:
    if not block.strip():
        return []
    items: list[ProjectItem] = []
    current_name = ""
    bullets: list[str] = []
    description_lines: list[str] = []

    def flush() -> None:
        nonlocal current_name, bullets, description_lines
        if current_name or bullets or description_lines:
            items.append(
                ProjectItem(
                    name=current_name or "Project",
                    description=" ".join(description_lines).strip(),
                    bullets=bullets[:],
                )
            )
        current_name, bullets, description_lines = "", [], []

    for line in block.splitlines():
        bullet = BULLET_RE.match(line)
        if bullet:
            bullets.append(bullet.group(1).strip())
        elif line.strip() and not current_name:
            current_name = line.strip()
        elif line.strip():
            if bullets or description_lines:
                flush()
                current_name = line.strip()
            else:
                description_lines.append(line.strip())
    flush()
    return items


def _parse_education(block: str) -> list[EducationItem]:
    items: list[EducationItem] = []
    for raw in re.split(r"\n\s*\n", block):
        lines = [line.strip() for line in raw.splitlines() if line.strip()]
        if not lines:
            continue
        dates = DATE_RE.search(raw)
        date_text = dates.group(0) if dates else None
        credential = DATE_RE.sub("", lines[0]).strip(" |,-")
        school = DATE_RE.sub("", lines[-1]).strip(" |,-") if len(lines) > 1 else ""
        items.append(
            EducationItem(
                school=school,
                credential=credential or lines[0],
                dates=date_text,
                details=" ".join(lines[1:]),
            )
        )
    return items


def _lines_as_list(block: str) -> list[str]:
    items = []
    for line in block.splitlines():
        bullet = BULLET_RE.match(line)
        value = bullet.group(1).strip() if bullet else line.strip()
        if value:
            items.append(value)
    return items


def parse_resume_text(
    text: str,
    *,
    filename: str = "resume.txt",
    source_format: str = "txt",
    extraction: ExtractionResult | None = None,
    original_bytes: bytes | None = None,
) -> ResumeDocument:
    warnings = list(extraction.warnings) if extraction else []
    preamble, sections, duplicates = _split_sections(text)
    if duplicates:
        warnings.append(
            "Duplicate sections detected: " + ", ".join(sorted(set(duplicates))) + ". Content was kept."
        )

    contact = _parse_contact(preamble, text)
    technical, soft = _split_skills(sections.get("skills", ""))
    experience = _parse_experience(sections.get("experience", ""))
    projects = _dedupe_projects(_parse_projects(sections.get("projects", "")))
    education = _parse_education(sections.get("education", ""))
    certifications = [
        item for item in _lines_as_list(sections.get("certifications", "")) if is_real_certification(item)
    ]
    summary_source = sections.get("summary", "").strip() or preamble
    summary = strip_meta_text(summary_source)
    achievements = _lines_as_list(sections.get("achievements", ""))

    known = set(SECTION_ALIASES)
    other = {key: value for key, value in sections.items() if key not in known}

    confidence = 0.35
    if contact.email or contact.phone:
        confidence += 0.15
    if experience:
        confidence += 0.2
    if technical:
        confidence += 0.15
    if education:
        confidence += 0.1
    if sections:
        confidence += 0.05
    confidence = min(confidence, 0.98)

    if not experience and not projects and not technical:
        warnings.append(
            "The parser could not confidently identify experience, projects, or skills. "
            "Review the extracted text before tailoring."
        )

    sha = hashlib.sha256(original_bytes or text.encode("utf-8")).hexdigest()
    document = ResumeDocument(
        source_filename=filename,
        source_format=source_format,
        raw_text=text,
        original_sha256=sha,
        contact=contact,
        summary=summary,
        technical_skills=technical,
        soft_skills=soft,
        experience=experience,
        projects=projects,
        education=education,
        certifications=certifications,
        achievements=achievements,
        other_sections=other,
        warnings=warnings,
        scanned_pdf=bool(extraction.scanned_pdf) if extraction else False,
        ocr_used=bool(extraction.ocr_used) if extraction else False,
        ocr_available=bool(extraction.ocr_available) if extraction else False,
        extraction_confidence=round(confidence, 2),
        duplicate_sections=duplicates,
    )
    return sanitize_resume(document)


def _clean_punct(text: str) -> str:
    return re.sub(r"\s+([.,;:!?])", r"\1", text)


def resume_to_markdown(resume: ResumeDocument) -> str:
    lines: list[str] = []
    contact = resume.contact
    if contact.name:
        lines.append(f"# {contact.name}")
    contact_bits = [bit for bit in [contact.email, contact.phone, contact.location, *contact.links] if bit]
    if contact_bits:
        lines.append(" | ".join(contact_bits))
        lines.append("")
    if resume.summary:
        lines.extend(["## Professional Summary", resume.summary, ""])
    if resume.technical_skills or resume.soft_skills:
        lines.append("## Skills")
        if resume.technical_skills:
            lines.append(", ".join(resume.technical_skills))
        if resume.soft_skills:
            lines.append("Soft skills: " + ", ".join(resume.soft_skills))
        lines.append("")
    if resume.experience:
        lines.append("## Experience")
        for job in resume.experience:
            header = " | ".join(part for part in [job.title, job.employer] if part)
            dates = " - ".join(part for part in [job.start, job.end] if part)
            lines.append(f"**{header}**" + (f" ({dates})" if dates else ""))
            for bullet in job.bullets:
                lines.append(f"- {bullet}")
            lines.append("")
    if resume.projects:
        lines.append("## Projects")
        for project in resume.projects:
            lines.append(f"**{project.name}**")
            if project.description:
                lines.append(project.description)
            for bullet in project.bullets:
                lines.append(f"- {bullet}")
            lines.append("")
    if resume.education:
        lines.append("## Education")
        for edu in resume.education:
            lines.append(" | ".join(part for part in [edu.credential, edu.school, edu.dates] if part))
        lines.append("")
    if resume.certifications:
        lines.append("## Certifications")
        for cert in resume.certifications:
            lines.append(f"- {cert}")
        lines.append("")
    if resume.achievements:
        lines.append("## Achievements")
        for item in resume.achievements:
            lines.append(f"- {item}")
        lines.append("")
    return _clean_punct("\n".join(lines).strip()) + "\n"
