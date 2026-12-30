"""Validate generated claims against source resume evidence."""

from __future__ import annotations

import re

from app.schemas import ClaimIssue, ResumeDocument
from app.scoring.ats import skill_mentioned

METRIC_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*%|\$\s*\d[\d,]*(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(?:x|k|m|million|billion|users|customers|hours|days|weeks)\b)",
    re.I,
)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
LIST_MARKER_RE = re.compile(r"(?m)^\s*\d+[.)]\s+")
PLACEHOLDER_RE = re.compile(r"\[optional:[^\]]*\]", re.I)


def _source_blob(resume: ResumeDocument) -> str:
    return resume.raw_text.lower()


def extract_metrics(text: str) -> set[str]:
    return {re.sub(r"\s+", "", match.group(0).lower()) for match in METRIC_RE.finditer(text)}


def extract_numbers(text: str) -> set[str]:
    values = set()
    cleaned = LIST_MARKER_RE.sub("", text)
    for match in re.finditer(r"\b\d+(?:\.\d+)?\b", cleaned):
        token = match.group(0)
        if YEAR_RE.fullmatch(token):
            continue
        values.add(token)
    return values


def strip_placeholders(text: str) -> str:
    cleaned = PLACEHOLDER_RE.sub("", text)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def validate_chat_answer(source: ResumeDocument, answer: str) -> list[ClaimIssue]:
    """Chat may use numbered lists. Only block claims that invent candidate facts."""
    issues = []
    source_text = _source_blob(source)
    for metric in sorted(extract_metrics(answer) - extract_metrics(source.raw_text)):
        issues.append(
            ClaimIssue(
                claim=metric,
                reason="This metric does not appear in the original resume.",
                severity="block",
            )
        )
    for marker in ["increased revenue", "reduced latency by", "led a team of"]:
        if marker in answer.lower() and marker not in source_text:
            issues.append(
                ClaimIssue(
                    claim=marker,
                    reason="This achievement language is not supported by the original resume.",
                    severity="block",
                )
            )
    return issues


def validate_claims(source: ResumeDocument, generated_text: str) -> list[ClaimIssue]:
    issues: list[ClaimIssue] = []
    source_text = _source_blob(source)
    source_metrics = extract_metrics(source.raw_text)
    generated_metrics = extract_metrics(generated_text)

    for metric in sorted(generated_metrics - source_metrics):
        issues.append(
            ClaimIssue(
                claim=metric,
                reason="This metric does not appear in the original resume.",
                severity="block",
            )
        )

    source_numbers = extract_numbers(source.raw_text)
    for number in sorted(extract_numbers(generated_text) - source_numbers):
        # Allow small ordinal/count differences only if the number exists in source.
        issues.append(
            ClaimIssue(
                claim=number,
                reason="This number does not appear in the original resume.",
                severity="block",
            )
        )

    employers = {job.employer.lower() for job in source.experience if job.employer}
    # Detect new capitalized employer-like phrases is hard; check known hallucination markers.
    invented_markers = [
        "increased revenue",
        "reduced latency by",
        "improved performance by",
        "led a team of",
        "managed a team of",
    ]
    lowered = generated_text.lower()
    for marker in invented_markers:
        if marker in lowered and marker not in source_text:
            issues.append(
                ClaimIssue(
                    claim=marker,
                    reason="This achievement language is not supported by the original resume.",
                    severity="block",
                )
            )

    # Skills mentioned as if owned must exist in source skills or raw text.
    skill_section = re.search(r"skills\n(.+?)(?:\n## |\Z)", generated_text, re.I | re.S)
    if skill_section:
        for skill in re.split(r"[,|\n]", skill_section.group(1)):
            token = skill.strip(" -*").lower()
            token = re.sub(r"^soft skills:\s*", "", token)
            if len(token) < 2:
                continue
            known_soft = {s.lower() for s in source.soft_skills}
            if (
                not skill_mentioned(token, source_text)
                and token not in {s.lower() for s in source.technical_skills}
                and token not in known_soft
            ):
                issues.append(
                    ClaimIssue(
                        claim=skill.strip(),
                        reason="This skill is not present in the original resume.",
                        severity="block",
                    )
                )

    for employer in employers:
        if employer and employer not in lowered and employer in source_text:
            # Dropping an employer is a warning, not a fabricated claim.
            issues.append(
                ClaimIssue(
                    claim=employer,
                    reason="An original employer may be missing from the tailored resume.",
                    severity="warn",
                )
            )
    return issues


STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "into", "onto", "over",
    "under", "about", "after", "before", "during", "while", "their", "them",
    "they", "have", "has", "had", "was", "were", "been", "being", "are", "is",
    "a", "an", "of", "to", "in", "on", "by", "or", "as", "at",
}


def _stem(token: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    return token


def content_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for raw in re.findall(r"[a-z0-9+#.]+", text.lower()):
        token = raw.strip(".")
        if not token or token in STOPWORDS or len(token) <= 2:
            continue
        if "." in token or "+" in token or "#" in token:
            tokens.add(token)
        else:
            tokens.add(_stem(token))
    return tokens


REWRITE_VERBS = {
    "develop",
    "build",
    "create",
    "collaborat",
    "support",
    "assist",
    "use",
    "experience",
    "maintain",
    "implement",
    "design",
    "write",
    "lead",
    "manage",
}


def bullet_is_grounded(source_bullet: str, rewrite: str, resume: ResumeDocument) -> bool:
    """Reject rewrites that introduce technologies, nouns, or metrics absent from the source."""
    allowed = content_tokens(source_bullet) | content_tokens(resume.raw_text) | REWRITE_VERBS
    introduced = content_tokens(rewrite) - allowed
    if introduced:
        return False
    if extract_metrics(rewrite) - extract_metrics(source_bullet) - extract_metrics(resume.raw_text):
        return False
    if extract_numbers(rewrite) - extract_numbers(source_bullet) - extract_numbers(resume.raw_text):
        return False
    return True


def strip_unsupported_metrics(source: ResumeDocument, generated_text: str) -> str:
    """Remove sentences that introduce metrics absent from the source."""
    source_metrics = extract_metrics(source.raw_text)
    source_numbers = extract_numbers(source.raw_text)
    kept: list[str] = []
    for line in generated_text.splitlines():
        metrics = extract_metrics(line)
        numbers = extract_numbers(line)
        if (metrics - source_metrics) or (numbers - source_numbers - {n for n in numbers if YEAR_RE.fullmatch(n)}):
            # Keep the line only if it has no new numbers; otherwise drop the fabricated metric line.
            if metrics - source_metrics or (numbers - source_numbers):
                continue
        kept.append(line)
    return "\n".join(kept)
