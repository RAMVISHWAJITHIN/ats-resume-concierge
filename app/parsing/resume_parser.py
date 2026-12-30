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
    "skills": ["skills", "technical skills", "technologies", "tech stack"],
    "experience": [
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "work history",
    ],
    "projects": ["projects", "personal projects", "selected projects", "relevant projects"],
    "education": ["education", "academic background"],
    "certifications": ["certifications", "certificates", "licenses"],
    "achievements": ["achievements", "awards", "honors", "accomplishments"],
    "key_strengths": ["key strengths", "strengths"],
    "core_competencies": ["core competencies"],
    "soft_skills": ["soft skills"],
    "languages": ["languages"],
    "interests": ["interests", "hobbies"],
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
BULLET_RE = re.compile(r"^\s*(?:[-*•●▪◦‣\u2013\u2014]|\d+[.)]|o)\s+(.*)$|^\s*[•●▪◦‣]\s*(.*)$")
CATEGORY_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 &/+.-]{0,40}):\s*(.*)$")
DEGREE_START_RE = re.compile(
    r"^(?:b\.?\s*tech|b\.?\s*e\.?|b\.?\s*s\.?|b\.?\s*a\.?|bachelor|m\.?\s*tech|m\.?\s*s\.?|m\.?\s*a\.?|"
    r"master|mba|ph\.?\s*d|intermediate|high school|secondary school|ssc|hsc|diploma|"
    r"class\s*(?:x{1,2}|10|12)|(?:10th|12th))\b",
    re.I,
)
DEGREE_RANK = (
    (re.compile(r"\b(?:ph\.?\s*d|doctor)", re.I), 100),
    (re.compile(r"\b(?:m\.?\s*tech|m\.?\s*s\.?|m\.?\s*a\.?|master|mba)\b", re.I), 90),
    (re.compile(r"\b(?:b\.?\s*tech|b\.?\s*e\.?|b\.?\s*s\.?|b\.?\s*a\.?|bachelor)\b", re.I), 80),
    (re.compile(r"\bdiploma\b", re.I), 70),
    (re.compile(r"\b(?:intermediate|hsc|12th|class\s*(?:xii|12))\b", re.I), 50),
    (re.compile(r"\b(?:high school|secondary|ssc|10th|class\s*(?:x|10))\b", re.I), 40),
)
TERMINAL_RE = re.compile(r"[.!?]$")
LINK_RE = re.compile(r"https?://[^\s]+|(?:linkedin|github)\.com/[^\s]+", re.I)


def _normalize_heading(line: str) -> str:
    heading = re.sub(r"[^a-z ]", "", line.lower()).strip()
    if " " in heading and all(len(part) == 1 for part in heading.split()):
        heading = heading.replace(" ", "")
    return heading


def _strip_bullet_glyphs(line: str) -> str:
    value = line.strip()
    while True:
        match = BULLET_RE.match(value)
        if not match:
            return value
        updated = (match.group(1) or match.group(2) or "").strip()
        if updated == value:
            return value
        value = updated


def _canonical_section(line: str) -> str | None:
    heading = _normalize_heading(_strip_bullet_glyphs(line))
    if not heading or len(heading) > 40:
        return None
    if heading.endswith(" summary") or heading in {"github profile summary", "profile summary"}:
        return "summary"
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
    labeled = re.findall(
        r"(?im)\b(email|e-mail|github|mobile|phone|webpage|website|linkedin)\s*:\s*(\S+)",
        full_text,
    )
    for label, value in labeled:
        kind = label.lower()
        if kind in {"email", "e-mail"} and not email_match:
            email_match = EMAIL_RE.search(value) or email_match
        elif kind in {"mobile", "phone"} and not phone_match:
            phone_match = PHONE_RE.search(value)
        elif kind in {"github", "webpage", "website", "linkedin"}:
            links.append(value.rstrip(".,;"))
    name = None
    contact_label = re.compile(r"(?i)\b(email|github|mobile|phone|webpage|website|linkedin)\s*:")
    for line in blob.splitlines():
        stripped = line.split("|", 1)[0].strip()
        if not stripped or contact_label.search(line) or EMAIL_RE.search(stripped) or PHONE_RE.search(stripped):
            continue
        if stripped.lower() in {"software engineer", "engineer", "developer"}:
            continue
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


def _clean_skill_text(value: str) -> str:
    text = value.replace(".,", ",").replace(",.", ",")
    text = re.sub(r"\s+", " ", text).strip(" \t,;")
    text = re.sub(r"\s+,", ",", text)
    return text.strip(" .")


def _join_skill_lines(block: str) -> list[str]:
    joined: list[str] = []
    for raw in block.splitlines():
        line = _strip_bullet_glyphs(raw)
        if not line:
            continue
        if joined and not CATEGORY_RE.match(line):
            previous = joined[-1]
            wrapped = (
                bool(CATEGORY_RE.match(previous))
                or previous.endswith((",", "/", "&", "-"))
                or line[:1].islower()
                or line[:1].isdigit()
            )
            if wrapped:
                joined[-1] = f"{previous} {line}"
                continue
        joined.append(line)
    return [_clean_skill_text(line) for line in joined if _clean_skill_text(line)]


def _split_skills(block: str) -> tuple[list[str], list[str]]:
    technical: list[str] = []
    soft: list[str] = []
    lines = _join_skill_lines(block)
    categorized = any(CATEGORY_RE.match(line) for line in lines)
    if categorized:
        for line in lines:
            match = CATEGORY_RE.match(line)
            if not match:
                if line:
                    technical.append(line)
                continue
            label, rest = match.group(1).strip(), _clean_skill_text(match.group(2))
            if not rest:
                continue
            entry = f"{label}: {rest}"
            if label.lower() in {"soft skills", "strengths"}:
                soft.extend(item.strip() for item in rest.split(",") if item.strip())
            else:
                technical.append(entry)
        return list(dict.fromkeys(technical)), list(dict.fromkeys(soft))

    raw_parts = re.split(r"[,|•;/]", " ".join(lines))
    for part in raw_parts:
        skill = _clean_skill_text(part).strip(" -:\t")
        if not skill or len(skill) > 60:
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
            # A date-only line followed by the role is still the same job.
            if not any(BULLET_RE.match(item) for item in current) and not DATE_RE.search(line):
                current.append(line)
                continue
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
        header = _strip_bullet_glyphs(chunk[0])
        location = None
        next_line = _strip_bullet_glyphs(chunk[1]) if len(chunk) > 1 else ""
        next_right = next_line.split("|", 1)[1].strip() if "|" in next_line else ""
        two_column = bool(
            "|" in header
            and next_right
            and DATE_RE.search(next_right)
            and not DATE_RE.search(header)
        )
        if two_column:
            employer_part, location_part = (part.strip() for part in header.split("|", 1))
            role_part = next_line.split("|", 1)[0].strip()
            header = f"{role_part} | {employer_part}"
            location = DATE_RE.sub("", location_part).strip(" |,-") or None
            chunk = [header, *chunk[2:]]
        dates = DATE_RE.search(text)
        bullets = []
        body_lines = []
        for line in chunk[1:]:
            bullet = BULLET_RE.match(line)
            if bullet:
                text = _strip_bullet_glyphs(line)
                if text:
                    bullets.append(text)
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
            left, right = (part.strip() for part in header.split(",", 1))
            left_is_title = any(re.search(rf"\b{re.escape(hint)}\b", left, re.I) for hint in _TITLE_HINTS)
            date_line = next((line for line in chunk[1:] if DATE_RE.search(line)), "")
            date_only = bool(date_line) and not DATE_RE.sub("", date_line).strip(" -|,")
            role_line = next(
                (
                    line
                    for line in chunk[1:]
                    if line.strip() and not DATE_RE.search(line) and not BULLET_RE.match(line)
                ),
                "",
            )
            if not left_is_title and date_only and role_line:
                employer = _strip_trailing_location(header)
                location = header[len(employer) :].strip(" ,") or location
                title = role_line
                body_lines = [line for line in body_lines if line != role_line]
            else:
                title, employer = left, right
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
                location=location,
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


def _is_continuation(previous: str, line: str) -> bool:
    if not previous or not line or BULLET_RE.match(line) or _canonical_section(line):
        return False
    if "|" in line and line[:1].isupper():
        return False
    if line[0].islower() or line[0].isdigit() or line[0] == "%":
        return True
    # An unfinished bullet can wrap onto the next line even when that line starts uppercase.
    if BULLET_RE.match(previous):
        previous_text = _strip_bullet_glyphs(previous)
        return bool(previous_text) and not TERMINAL_RE.search(previous_text)
    return False


def _merge_wrapped_lines(block: str) -> list[str]:
    merged: list[str] = []
    for raw in block.splitlines():
        line = raw.strip()
        if not line:
            continue
        if merged and _is_continuation(merged[-1], line):
            merged[-1] = f"{merged[-1]} {line}"
            continue
        merged.append(line)
    return merged


def _parse_projects(block: str) -> list[ProjectItem]:
    if not block.strip():
        return []
    items: list[ProjectItem] = []
    current_name = ""
    current_date = ""
    bullets: list[str] = []
    description_lines: list[str] = []

    def flush() -> None:
        nonlocal current_name, current_date, bullets, description_lines
        if current_name or bullets or description_lines:
            found = DATE_RE.search(current_date)
            items.append(
                ProjectItem(
                    name=re.sub(r"\s+", " ", current_name or "Project").strip(),
                    description=" ".join(description_lines).strip(),
                    bullets=bullets[:],
                    date=found.group(0) if found else None,
                    start=found.group(1) if found else None,
                    end=found.group(2) if found else None,
                )
            )
        current_name, current_date, bullets, description_lines = "", "", [], []

    for line in _merge_wrapped_lines(block):
        bullet = BULLET_RE.match(line)
        left, right = (part.strip() for part in line.split("|", 1)) if "|" in line else (line, "")
        if right and not DATE_RE.search(right) and ("," in right or len(right.split()) > 4):
            left, right = line, ""
        if bullet:
            text = _strip_bullet_glyphs(line)
            if text:
                bullets.append(text)
        elif not current_name:
            current_name = _strip_bullet_glyphs(left)
        elif bullets or description_lines:
            flush()
            current_name = _strip_bullet_glyphs(left)
        else:
            dated = DATE_RE.search(left)
            if dated:
                current_date = dated.group(0)
                left = DATE_RE.sub("", left).strip(" |,-")
            description_lines.append(_strip_bullet_glyphs(left))
            if right and DATE_RE.search(right):
                current_date = right
    flush()
    return items


def _degree_rank(text: str) -> int:
    for pattern, rank in DEGREE_RANK:
        if pattern.search(text):
            return rank
    return 0


def _education_from_lines(lines: list[str]) -> EducationItem | None:
    cleaned = [_strip_bullet_glyphs(line) for line in lines if _strip_bullet_glyphs(line)]
    if not cleaned:
        return None
    blob = " ".join(cleaned)
    dates = DATE_RE.search(blob)
    date_text = dates.group(0) if dates else None
    credential = ""
    school = ""
    details: list[str] = []
    for line in cleaned:
        bare = DATE_RE.sub("", line).strip(" |,-")
        if not bare:
            continue
        if not credential and (DEGREE_START_RE.search(bare) or not school):
            credential = bare
            continue
        score = re.search(r"\b(?:CGPA|GPA)\b[:\s]*[0-9.]+|[0-9.]+\s*%|[0-9.]+\s*CGPA", bare, re.I)
        institution = bare
        if score:
            institution = bare[: score.start()].strip(" -|,")
            details.append(score.group(0))
        if institution and not school:
            school = institution
            continue
        if institution:
            details.append(institution)
    if not credential:
        credential = cleaned[0]
    if school == credential:
        school = ""
    return EducationItem(
        school=school,
        credential=credential,
        dates=date_text,
        details=" ".join(details),
    )


def _is_institution_line(line: str) -> bool:
    if DEGREE_START_RE.search(line) or DATE_RE.search(line):
        return False
    if re.fullmatch(r".*(?:CGPA|GPA|%).*", line, re.I) and len(line.split()) <= 4:
        return False
    return bool(re.search(r"\b(?:university|college|school|institute|academy|board)\b", line, re.I))


def _parse_education(block: str) -> list[EducationItem]:
    lines = []
    for line in block.splitlines():
        cleaned = _strip_bullet_glyphs(line)
        if not cleaned:
            continue
        if "|" in cleaned:
            left, right = (part.strip() for part in cleaned.split("|", 1))
            keep_right = bool(
                DATE_RE.search(right)
                or re.search(r"\b(?:CGPA|GPA)\b|[0-9.]+\s*%|[0-9.]+\s*CGPA", right, re.I)
            )
            cleaned = f"{left} {right}" if keep_right else left
        lines.append(cleaned)
    if not lines:
        return []
    degree_indexes = [
        index
        for index, line in enumerate(lines)
        if DEGREE_START_RE.search(line) or re.search(r"\b(?:12th|10th)\b", line, re.I)
    ]
    if not degree_indexes:
        groups = [[line.strip() for line in raw.splitlines() if line.strip()] for raw in re.split(r"\n\s*\n", block)]
        items = [item for group in groups if (item := _education_from_lines(group))]
        items.sort(key=lambda item: _degree_rank(f"{item.credential} {item.school}"), reverse=True)
        return items

    institution_indexes = [index for index, line in enumerate(lines) if _is_institution_line(line)]
    used_institutions: set[int] = set()
    items: list[EducationItem] = []
    for degree_index in degree_indexes:
        degree_line = lines[degree_index]
        nearest = None
        nearest_distance = 10**6
        for institution_index in institution_indexes:
            if institution_index in used_institutions:
                continue
            distance = abs(institution_index - degree_index)
            if distance < nearest_distance:
                nearest = institution_index
                nearest_distance = distance
        school = ""
        if nearest is not None and nearest_distance <= 2:
            used_institutions.add(nearest)
            school = DATE_RE.sub("", lines[nearest]).strip(" |,-")
        dates = None
        date_distance = 10**6
        details: list[str] = []
        score_distance = 10**6
        for index, line in enumerate(lines):
            distance = abs(index - degree_index)
            if distance > 2:
                continue
            found = DATE_RE.search(line)
            if found and distance < date_distance:
                dates = found.group(0)
                date_distance = distance
            scores = re.findall(r"\b(?:CGPA|GPA)\b[:\s]*[0-9.]+|[0-9.]+\s*%|[0-9.]+\s*CGPA", line, re.I)
            if scores and distance < score_distance:
                details = scores
                score_distance = distance
        credential = DATE_RE.sub("", degree_line).strip(" |,-")
        score_in_credential = re.search(
            r"\b(?:CGPA|GPA)\b[:\s]*[0-9.]+|[0-9.]+\s*%|[0-9.]+\s*CGPA",
            credential,
            re.I,
        )
        if score_in_credential and DEGREE_START_RE.search(credential) and not re.search(r"\b(?:12th|10th)\b", credential, re.I):
            credential = credential[: score_in_credential.start()].strip(" -|,;")
        items.append(
            EducationItem(
                school=school,
                credential=credential or degree_line,
                dates=dates,
                details=" ".join(details),
            )
        )
    items.sort(key=lambda item: _degree_rank(f"{item.credential} {item.school}"), reverse=True)
    return items


def _lines_as_list(block: str) -> list[str]:
    items = []
    for line in _merge_wrapped_lines(block):
        value = _strip_bullet_glyphs(line)
        if value and not _canonical_section(value):
            items.append(value)
    return items


_CONTACT_LABEL_RE = re.compile(
    r"(?i)\b(email|e-mail|github|mobile|phone|webpage|website|linkedin)\s*:"
)
_TITLE_FRAGMENT_RE = re.compile(
    r"^(?:(?:senior|junior|lead|staff|principal|software|frontend|backend|full[- ]stack|web|data)\s+)*"
    r"(?:engineer|developer|intern|manager|analyst|designer|consultant|specialist)s?$",
    re.I,
)


def _preamble_summary(preamble: str, contact: ContactInfo) -> str:
    kept: list[str] = []
    for raw in preamble.splitlines():
        line = raw.strip()
        if not line:
            continue
        left = line.split("|", 1)[0].strip()
        if contact.name and left.lower() == contact.name.lower():
            continue
        if contact.location and line.lower() == contact.location.lower():
            continue
        if _CONTACT_LABEL_RE.search(line) or EMAIL_RE.search(line) or PHONE_RE.search(line) or LINK_RE.search(line):
            continue
        if _TITLE_FRAGMENT_RE.match(left):
            continue
        words = line.split()
        if len(words) >= 5 or (len(words) >= 3 and TERMINAL_RE.search(line)):
            kept.append(line)
    return " ".join(kept)


def _clean_summary(summary: str, contact: ContactInfo) -> str:
    text = summary
    for bit in [contact.name, contact.email, contact.phone, contact.location, *contact.links]:
        if bit:
            text = re.sub(re.escape(bit), " ", text, flags=re.I)
    text = EMAIL_RE.sub(" ", text)
    text = PHONE_RE.sub(" ", text)
    text = LINK_RE.sub(" ", text)
    text = re.sub(
        r"\b(?:github profile summary|professional summary|profile summary|github profile)\b",
        " ",
        text,
        flags=re.I,
    )
    text = re.sub(r"[|]+", " ", text)
    return re.sub(r"\s+", " ", text).strip(" ,;-")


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
    summary_source = sections.get("summary", "").strip() or _preamble_summary(preamble, contact)
    summary = _clean_summary(strip_meta_text(summary_source), contact) if summary_source else ""
    achievements = _lines_as_list(sections.get("achievements", ""))

    structured = {"summary", "skills", "experience", "projects", "education", "certifications", "achievements"}
    other = {key: "\n".join(_lines_as_list(value)) for key, value in sections.items() if key not in structured}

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
