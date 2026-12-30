"""Deterministic, explainable ATS scoring. The LLM never invents the score."""

from __future__ import annotations

import re
from collections import Counter

from app.analysis.jd_analyzer import analyze_job_description
from app.config import get_settings
from app.parsing.resume_parser import parse_resume_text, resume_to_markdown
from app.schemas import AtsScore, JobDescription, ResumeDocument, ScoreBreakdown
from app.security.guard import evidence_without_injection
from app.security.sanitize import sanitize_resume

BACHELOR_MARKERS = [
    "bachelor",
    "b.tech",
    "btech",
    "b.e",
    "b.e.",
    "b.s",
    "bs ",
    "bsc",
    "b.sc",
    "b.a",
]
MASTER_MARKERS = ["master", "m.tech", "mtech", "m.s", "msc", "m.sc", "mba"]
RELATED_FIELD_MARKERS = [
    "computer",
    "software",
    "information technology",
    "information systems",
    "computer science",
    "computer engineering",
    "cse",
    "it",
]
SKILL_ALIASES = {
    "javascript": ["javascript", "js", "ecmascript"],
    "js": ["javascript", "js", "ecmascript"],
    "node.js": ["node.js", "nodejs", "node"],
    "nodejs": ["node.js", "nodejs", "node"],
    "node": ["node.js", "nodejs", "node"],
    "react": ["react", "react.js", "reactjs"],
    "typescript": ["typescript", "ts"],
    "postgres": ["postgresql", "postgres"],
    "postgresql": ["postgresql", "postgres"],
    "scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "sklearn": ["scikit-learn", "sklearn", "scikit learn"],
}

VAGUE_PHRASES = [
    "hardworking",
    "team player",
    "results-driven",
    "results driven",
    "dynamic professional",
    "self-motivated",
    "self motivated",
    "passionate individual",
    "go-getter",
    "go getter",
    "responsible for",
    "worked on",
    "helped with",
    "good knowledge of",
    "familiar with",
    "excellent communication skills",
    "detail-oriented",
    "detail oriented",
    "highly motivated",
]

STANDARD_HEADINGS = [
    "summary",
    "experience",
    "education",
    "skills",
    "projects",
    "certifications",
]


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower())


TERM_VARIANTS = {
    "communication": ("communication", "communicate", "communicates", "communicated", "communicating"),
    "communicate": ("communication", "communicate", "communicates", "communicated", "communicating"),
}


_SKILL_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9+#.]*")


def _contains_term(haystack: str, term: str) -> bool:
    pattern = r"(?<![A-Za-z0-9+#])" + re.escape(term.lower()) + r"(?![A-Za-z0-9+#])"
    return re.search(pattern, haystack) is not None


def skill_mentioned(skill: str, text: str) -> bool:
    """True when a skill or known alias appears as a whole token, not a substring."""
    lowered = skill.lower().strip()
    if not lowered or not text:
        return False
    haystack = text.lower()
    tokens = {token.lower() for token in _SKILL_TOKEN_RE.findall(haystack)}
    for alias in _alias_terms(lowered):
        alias = alias.lower().strip()
        if not alias:
            continue
        if " " in alias:
            if _contains_term(haystack, alias):
                return True
        elif alias in tokens or _contains_term(haystack, alias):
            return True
    return False


def _contains_requirement(haystack: str, term: str) -> bool:
    variants = TERM_VARIANTS.get(term.lower().strip(), (term.lower(),))
    return any(_contains_term(haystack, variant) for variant in variants)


def _skill_evidence(resume: ResumeDocument) -> str:
    parts = [" ".join(resume.technical_skills), " ".join(resume.soft_skills)]
    for job in resume.experience:
        parts.extend(job.bullets)
    for project in resume.projects:
        parts.extend(project.bullets)
    parts.extend(resume.other_sections.values())
    parts.extend(resume.achievements)
    return _normalize(evidence_without_injection(" ".join(parts)))


def _experience_evidence(resume: ResumeDocument) -> str:
    parts: list[str] = []
    for job in resume.experience:
        parts.extend(job.bullets)
    for project in resume.projects:
        parts.extend(project.bullets)
    return _normalize(evidence_without_injection(" ".join(parts)))


def _degree_evidence(resume: ResumeDocument) -> str:
    return _normalize(
        " ".join(e.credential + " " + e.school + " " + (e.field or "") for e in resume.education)
    )


def resume_has_bachelor(resume: ResumeDocument) -> bool:
    blob = _degree_evidence(resume)
    return any(marker in blob for marker in BACHELOR_MARKERS + MASTER_MARKERS)


def _related_field(blob: str) -> bool:
    return any(marker in blob for marker in RELATED_FIELD_MARKERS)


def education_requirement_status(resume: ResumeDocument, requirement: str) -> str:
    blob = _degree_evidence(resume)
    if not blob.strip():
        return "unclear"
    lowered = requirement.lower()
    has_degree = resume_has_bachelor(resume) or any(marker in blob for marker in MASTER_MARKERS)
    if not has_degree:
        return "not met"
    if "related field" in lowered or _related_field(blob):
        return "met"
    field_tokens = [
        tok
        for tok in re.findall(r"[a-z]{4,}", lowered)
        if tok not in {"bachelor", "master", "degree", "related", "field", "science"}
    ]
    if not field_tokens or any(tok in blob for tok in field_tokens):
        return "met"
    return "unclear"


def _alias_terms(term: str) -> list[str]:
    lowered = term.lower().strip()
    return SKILL_ALIASES.get(lowered, [lowered])


def requirement_evidenced(term: str, evidence: str, resume: ResumeDocument) -> bool:
    lowered = term.lower()
    if "bachelor" in lowered or "master" in lowered or "degree" in lowered or "b.tech" in lowered:
        return education_requirement_status(resume, term) == "met"
    return any(_contains_requirement(evidence, alias) for alias in _alias_terms(term))


def _coverage(
    terms: list[str],
    evidence: str,
    resume: ResumeDocument | None = None,
) -> tuple[float, list[str], list[str]]:
    if not terms:
        return 100.0, [], []
    matched, missing = [], []
    for term in terms:
        evidenced = (
            requirement_evidenced(term, evidence, resume)
            if resume is not None
            else _contains_term(evidence, term)
        )
        if evidenced:
            matched.append(term)
        else:
            missing.append(term)
    return round(100.0 * len(matched) / len(terms), 2), matched, missing


def _experience_score(resume: ResumeDocument, jd: JobDescription, evidence: str) -> float:
    if not jd.responsibilities and not any(r.kind == "experience" for r in jd.requirements):
        return 70.0 if resume.experience else 40.0
    hits = 0
    total = 0
    for responsibility in jd.responsibilities:
        tokens = [tok for tok in re.findall(r"[a-z]{4,}", responsibility.lower()) if tok not in {"with", "that", "this", "from", "your"}]
        if not tokens:
            continue
        total += 1
        overlap = sum(1 for tok in tokens if tok in evidence)
        if overlap / len(tokens) >= 0.3:
            hits += 1
    years_req = next((r for r in jd.requirements if r.kind == "experience"), None)
    years_score = 60.0
    if years_req:
        needed = int(re.search(r"\d+", years_req.text).group(0)) if re.search(r"\d+", years_req.text) else 0
        # Count distinct year mentions / roles as a conservative proxy; never invent years.
        role_count = len(resume.experience)
        years_score = 100.0 if role_count >= max(1, needed // 3) else (50.0 if role_count else 15.0)
    resp_score = 100.0 * hits / total if total else 65.0
    title_bonus = 0.0
    if jd.title and resume.experience:
        title_tokens = list(re.findall(r"[a-z]{4,}", jd.title.lower()))
        titles = " ".join(job.title.lower() for job in resume.experience)
        if title_tokens and any(tok in titles for tok in title_tokens):
            title_bonus = 10.0
    return max(0.0, min(100.0, 0.6 * resp_score + 0.4 * years_score + title_bonus))


def _project_score(resume: ResumeDocument, jd: JobDescription, evidence: str) -> float:
    tech_terms = [r.text for r in jd.requirements if r.kind in {"technical_skill", "language", "framework", "library", "tool", "cloud", "database"}]
    project_blob = _normalize(
        " ".join(p.name + " " + " ".join(p.bullets) for p in resume.projects)
    )
    if not resume.projects and not resume.achievements:
        return 35.0 if resume.experience else 15.0
    if not tech_terms:
        return 70.0
    matched = sum(1 for term in tech_terms if _contains_term(project_blob, term))
    return round(100.0 * matched / len(tech_terms), 2)


def _education_score(resume: ResumeDocument, jd: JobDescription) -> float:
    edu_reqs = [r for r in jd.requirements if r.kind in {"education", "certification"}]
    if not edu_reqs:
        return 100.0 if resume.education or resume.certifications else 80.0
    hits = 0
    for req in edu_reqs:
        if req.kind == "education" and education_requirement_status(resume, req.text) == "met":
            hits += 1
            continue
        tokens = list(re.findall(r"[a-z]{3,}", req.text.lower()))
        blob = _degree_evidence(resume) + " " + _normalize(" ".join(resume.certifications))
        if any(tok in blob for tok in tokens):
            hits += 1
    return round(100.0 * hits / len(edu_reqs), 2)


def _formatting_score(resume_text: str, resume: ResumeDocument) -> tuple[float, list[str], list[str], list[str]]:
    text = resume_text
    lowered = _normalize(text)
    score = 40.0
    if resume.contact.email or resume.contact.phone:
        score += 10
    headings_found = sum(1 for heading in STANDARD_HEADINGS if heading in lowered)
    score += min(20.0, headings_found * 4)
    bullets = len(re.findall(r"(?m)^\s*[-*•]", text))
    if bullets >= 3:
        score += 10
    if re.search(r"\b(19|20)\d{2}\b", text):
        score += 8
    if "|" in text and text.count("|") > 12:
        score -= 8  # table-like layout
    if len(text) > 12000:
        score -= 6

    vague = [phrase for phrase in VAGUE_PHRASES if phrase in lowered]
    score -= min(15.0, len(vague) * 3)

    words = re.findall(r"[A-Za-z]{5,}", text.lower())
    counts = Counter(words)
    repeated = [word for word, count in counts.most_common(8) if count >= 6 and word not in {"experience", "skills"}]

    weak = []
    for line in text.splitlines():
        stripped = re.sub(r"^\s*[-*•]\s*", "", line).strip()
        if stripped and any(stripped.lower().startswith(prefix) for prefix in ["worked on", "helped", "responsible for", "assisted"]):
            weak.append(stripped)

    return max(0.0, min(100.0, score)), weak, vague, repeated


def score_resume(
    resume_text: str,
    jd_text: str,
    *,
    resume: ResumeDocument | None = None,
    jd: JobDescription | None = None,
    source_resume: ResumeDocument | None = None,
    weights: dict[str, float] | None = None,
) -> AtsScore:
    """Score a resume against a job description.

    Qualification components only credit skills evidenced in `source_resume`
    when provided. Unsupported keywords added later cannot raise that score.
    Formatting is scored separately from keywords.
    """
    settings = get_settings()
    weights = weights or settings.ats_weights()
    parsed_resume = sanitize_resume(resume or parse_resume_text(resume_text))
    parsed_jd = jd or analyze_job_description(jd_text)
    evidence_source = sanitize_resume(source_resume or parsed_resume)
    canonical = resume_to_markdown(parsed_resume)
    resume_text = canonical

    required_terms = [r.text for r in parsed_jd.requirements if r.category == "mandatory" and r.stated]
    preferred_terms = [r.text for r in parsed_jd.requirements if r.category == "preferred" and r.stated]
    tech_terms = [
        r.text
        for r in parsed_jd.requirements
        if r.stated and r.kind in {"technical_skill", "language", "framework", "library", "database", "cloud", "tool"}
    ]

    skill_evidence = _skill_evidence(evidence_source)
    listed_skills = _normalize(
        " ".join(evidence_source.technical_skills) + " " + " ".join(evidence_source.soft_skills)
    )
    degree_evidence = _degree_evidence(evidence_source)
    experience_evidence = _experience_evidence(evidence_source)

    def _term_evidence(term: str) -> str:
        lowered = term.lower()
        if "bachelor" in lowered or "degree" in lowered:
            return degree_evidence
        tech_kinds = {"technical_skill", "language", "framework", "library", "database", "cloud", "tool"}
        matching = next((req for req in parsed_jd.requirements if req.text == term), None)
        if matching and matching.kind in tech_kinds:
            return skill_evidence
        if matching and matching.kind == "education":
            return degree_evidence
        if matching and matching.kind == "certification":
            return _normalize(" ".join(evidence_source.certifications))
        if term in tech_terms:
            return skill_evidence
        return skill_evidence + " " + experience_evidence

    def _coverage_split(terms: list[str]) -> tuple[float, list[str], list[str]]:
        if not terms:
            return 100.0, [], []
        matched, missing = [], []
        for term in terms:
            if requirement_evidenced(term, _term_evidence(term), evidence_source):
                matched.append(term)
            else:
                missing.append(term)
        return round(100.0 * len(matched) / len(terms), 2), matched, missing

    required_coverage, matched_required, missing_required = _coverage_split(required_terms)
    preferred_coverage, matched_preferred, missing_preferred = _coverage_split(preferred_terms)
    tech_coverage, _, missing_tech = _coverage(tech_terms, listed_skills, evidence_source)

    scored_resume = parsed_resume if source_resume is None else source_resume
    experience = _experience_score(scored_resume, parsed_jd, _experience_evidence(scored_resume))
    projects = _project_score(scored_resume, parsed_jd, _experience_evidence(scored_resume))
    education = _education_score(parsed_resume if source_resume is None else source_resume, parsed_jd)
    formatting, weak, vague, repeated = _formatting_score(resume_text, parsed_resume)

    subscores = ScoreBreakdown(
        required_keywords=required_coverage,
        technical_skills=tech_coverage,
        experience=round(experience, 2),
        projects=projects,
        education=education,
        formatting=round(formatting, 2),
    )
    total = (
        subscores.required_keywords * weights["required_keywords"]
        + subscores.technical_skills * weights["technical_skills"]
        + subscores.experience * weights["experience"]
        + subscores.projects * weights["projects"]
        + subscores.education * weights["education"]
        + subscores.formatting * weights["formatting"]
    ) / 100.0
    total = round(max(0.0, min(100.0, total)), 2)

    qualification = (
        subscores.required_keywords * weights["required_keywords"]
        + subscores.technical_skills * weights["technical_skills"]
        + subscores.experience * weights["experience"]
        + subscores.projects * weights["projects"]
        + subscores.education * weights["education"]
    ) / max(1.0, (100.0 - weights["formatting"]))
    qualification = round(max(0.0, min(100.0, qualification)), 2)

    recommendations: list[str] = []
    if missing_required:
        recommendations.append(
            "Required items not evidenced on the resume: " + ", ".join(missing_required[:8]) + "."
        )
    if missing_tech:
        recommendations.append(
            "Do not add missing skills unless you actually have them. Gaps: " + ", ".join(missing_tech[:8]) + "."
        )
    if vague:
        recommendations.append("Replace vague phrasing with specific, evidenced statements.")
    if weak:
        recommendations.append("Rewrite weak bullets that start with phrases like 'worked on' or 'responsible for'.")
    if total < 90:
        recommendations.append(
            "A 90+ estimate is only realistic when the resume already evidences the role's real requirements."
        )
    recommendations.append(AtsScore.model_fields["disclaimer"].default)

    return AtsScore(
        total=total,
        qualification_total=qualification,
        weights=weights,
        subscores=subscores,
        required_coverage=required_coverage,
        preferred_coverage=preferred_coverage,
        matched_required=matched_required,
        missing_required=missing_required,
        matched_preferred=matched_preferred,
        missing_preferred=missing_preferred,
        weak_bullets=weak[:12],
        vague_language=vague,
        repeated_words=repeated,
        recommendations=recommendations,
    )


def score_document(
    resume: ResumeDocument,
    jd_text: str,
    *,
    jd: JobDescription | None = None,
) -> AtsScore:
    """Canonical score for a structured resume. Evidence is that resume only."""
    cleaned = sanitize_resume(resume)
    markdown = resume_to_markdown(cleaned)
    return score_resume(markdown, jd_text, resume=cleaned, jd=jd, source_resume=cleaned)
