"""Deterministic job description analysis with stated vs inferred requirements."""

from __future__ import annotations

import re

from app.schemas import JobDescription, Requirement, RequirementCategory, RequirementKind

SKILL_ALIASES = {
    "js": "javascript",
    "sklearn": "scikit-learn",
    "node": "node.js",
    "nodejs": "node.js",
    "reactjs": "react",
    "react.js": "react",
}

SKILL_CATALOG: dict[str, RequirementKind] = {
    "python": "language",
    "java": "language",
    "javascript": "language",
    "typescript": "language",
    "go": "language",
    "golang": "language",
    "rust": "language",
    "c++": "language",
    "c#": "language",
    "ruby": "language",
    "php": "language",
    "sql": "language",
    "r": "language",
    "kotlin": "language",
    "swift": "language",
    "react": "framework",
    "next.js": "framework",
    "nextjs": "framework",
    "vue": "framework",
    "angular": "framework",
    "django": "framework",
    "flask": "framework",
    "fastapi": "framework",
    "spring": "framework",
    "node.js": "framework",
    "nodejs": "framework",
    "express": "framework",
    "pandas": "library",
    "numpy": "library",
    "scikit-learn": "library",
    "sklearn": "library",
    "pytorch": "library",
    "tensorflow": "library",
    "postgresql": "database",
    "postgres": "database",
    "mysql": "database",
    "mongodb": "database",
    "redis": "database",
    "sqlite": "database",
    "aws": "cloud",
    "gcp": "cloud",
    "azure": "cloud",
    "docker": "tool",
    "kubernetes": "tool",
    "git": "tool",
    "linux": "tool",
    "terraform": "tool",
    "ci/cd": "tool",
    "graphql": "technical_skill",
    "rest": "technical_skill",
    "microservices": "technical_skill",
    "machine learning": "technical_skill",
    "data analysis": "technical_skill",
}

SOFT_SKILLS = [
    "communication",
    "leadership",
    "collaboration",
    "problem solving",
    "mentoring",
    "stakeholder management",
]

SENIORITY_PATTERNS = [
    ("intern", r"\bintern(ship)?\b"),
    ("junior", r"\b(junior|entry[- ]level|jr\.?)\b"),
    ("mid", r"\b(mid[- ]level|intermediate)\b"),
    ("senior", r"\b(senior|sr\.?)\b"),
    ("staff", r"\b(staff|principal)\b"),
    ("lead", r"\b(lead|manager|director|head of)\b"),
    ("executive", r"\b(vp|vice president|cto|ceo|executive)\b"),
]

MANDATORY_HINTS = re.compile(
    r"\b(required|must have|must-have|requirements?|minimum|you have|you will need)\b",
    re.I,
)
PREFERRED_HINTS = re.compile(
    r"\b(preferred|nice to have|nice-to-have|bonus|plus|desired)\b",
    re.I,
)


def _find_title(text: str) -> str | None:
    for line in text.splitlines()[:12]:
        stripped = line.strip()
        if 3 < len(stripped) < 80 and not stripped.endswith("."):
            if re.search(r"engineer|developer|manager|designer|analyst|scientist|intern|architect", stripped, re.I):
                return re.sub(r"^(job\s*title|title|role)\s*:\s*", "", stripped, flags=re.I).strip()
    match = re.search(
        r"(?:hiring|looking for|seeking)\s+(?:a|an)\s+([A-Z][A-Za-z0-9+/#. ]{3,60})",
        text,
    )
    return match.group(1).strip() if match else None


def _seniority(text: str) -> str | None:
    for label, pattern in SENIORITY_PATTERNS:
        if re.search(pattern, text, re.I):
            return label
    return None


def _heading_category(line: str) -> RequirementCategory | None:
    stripped = line.strip().lower().rstrip(":")
    if not stripped or len(stripped) > 40:
        return None
    if PREFERRED_HINTS.search(stripped) and not MANDATORY_HINTS.search(stripped):
        return "preferred"
    if re.search(r"responsib|you will|what you", stripped):
        return "contextual"
    if MANDATORY_HINTS.search(stripped) or stripped in {"requirements", "qualifications", "must have"}:
        return "mandatory"
    return None


def _category_for_span(text: str, start: int) -> RequirementCategory:
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", start)
    if line_end == -1:
        line_end = len(text)
    line = text[line_start:line_end]
    if PREFERRED_HINTS.search(line):
        return "preferred"
    if MANDATORY_HINTS.search(line):
        return "mandatory"
    section: RequirementCategory | None = None
    for raw in text[:line_start].splitlines():
        heading = _heading_category(raw)
        if heading:
            section = heading
    if section:
        return section
    return "contextual"


_CATEGORY_RANK = {"mandatory": 4, "preferred": 3, "optional": 2, "contextual": 1}


def _strongest_category(categories: list[RequirementCategory]) -> RequirementCategory:
    return max(categories, key=lambda item: _CATEGORY_RANK[item])


def _weight(category: RequirementCategory) -> float:
    return {"mandatory": 1.0, "preferred": 0.6, "optional": 0.3, "contextual": 0.2}[category]


def analyze_job_description(text: str) -> JobDescription:
    requirements: list[Requirement] = []
    seen: set[str] = set()
    lowered = text.lower()

    catalog = dict(SKILL_CATALOG)
    for alias, canonical in SKILL_ALIASES.items():
        catalog.setdefault(alias, SKILL_CATALOG.get(canonical, "technical_skill"))

    for skill, kind in catalog.items():
        pattern = r"(?<![A-Za-z0-9+#])" + re.escape(skill) + r"(?![A-Za-z0-9+#])"
        matches = list(re.finditer(pattern, lowered))
        if not matches:
            continue
        key = SKILL_ALIASES.get(skill.lower(), skill.lower())
        kind = SKILL_CATALOG.get(key, kind)
        skill = key
        if key in seen:
            continue
        seen.add(key)
        category = _strongest_category([_category_for_span(text, match.start()) for match in matches])
        requirements.append(
            Requirement(
                text=skill,
                category=category,
                kind=kind,
                weight=_weight(category),
                stated=True,
            )
        )

    for skill in SOFT_SKILLS:
        matches = list(re.finditer(r"\b" + re.escape(skill) + r"\b", lowered))
        if matches:
            category = _strongest_category([_category_for_span(text, match.start()) for match in matches])
            requirements.append(
                Requirement(
                    text=skill,
                    category=category,
                    kind="soft_skill",
                    weight=_weight(category),
                    stated=True,
                )
            )

    edu_match = re.search(
        r"(bachelor(?:'s)?(?:\s+degree)?[^\n]{0,80}|master(?:'s)?(?:\s+degree)?[^\n]{0,80}|b\.?\s*tech[^\n]{0,60}|phd[^\n]{0,40})",
        text,
        re.I,
    )
    if edu_match:
        edu_text = edu_match.group(1).strip(" .;")
        requirements.append(
            Requirement(
                text=edu_text,
                category=_category_for_span(text, edu_match.start()),
                kind="education",
                weight=0.8,
                stated=True,
            )
        )

    years = re.search(r"(\d+)\+?\s+years?", text, re.I)
    if years:
        requirements.append(
            Requirement(
                text=f"{years.group(1)}+ years of experience",
                category="mandatory",
                kind="experience",
                weight=0.9,
                stated=True,
            )
        )

    certs = re.findall(r"\b([A-Z]{2,}(?:\s+[A-Z][A-Za-z]+)?\s+certif(?:ied|ication))\b", text)
    for cert in certs:
        requirements.append(
            Requirement(text=cert, category="preferred", kind="certification", weight=0.5, stated=True)
        )

    responsibilities = []
    capture = False
    for line in text.splitlines():
        if re.search(r"responsib|you will|what you.?ll do|the role", line, re.I):
            capture = True
            continue
        if capture and re.search(r"requirement|qualification|about you|preferred", line, re.I):
            capture = False
        bullet = re.match(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$", line)
        if capture and bullet:
            responsibilities.append(bullet.group(1).strip())

    inferred_notes = []
    if "react" in seen and "javascript" not in seen and "typescript" not in seen:
        inferred_notes.append(
            "JavaScript or TypeScript is commonly expected with React, but it was not stated explicitly."
        )
        requirements.append(
            Requirement(
                text="javascript",
                category="contextual",
                kind="language",
                weight=0.2,
                stated=False,
            )
        )

    terminology = [req.text for req in requirements if req.stated][:25]
    return JobDescription(
        raw_text=text,
        title=_find_title(text),
        seniority=_seniority(text),
        requirements=requirements,
        responsibilities=responsibilities,
        terminology=terminology,
        inferred_notes=inferred_notes,
    )
