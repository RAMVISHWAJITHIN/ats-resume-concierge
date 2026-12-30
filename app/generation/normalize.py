"""Normalize resume fields without inventing content."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from app.generation.model import Run
from app.schemas import ContactInfo, ResumeDocument

ALLOWED_SCHEMES = {"http", "https", "mailto", "tel"}
BULLET_PREFIX = re.compile(r"^\s*(?:[-*•●▪◦‣\u2013\u2014]|->|→|\d+[.)]|o\b)\s*")
MD_MARKS = re.compile(r"(\*\*|__|\*|_|`)")
WHITESPACE = re.compile(r"\s+")
MONTHS = {
    "jan": "Jan",
    "january": "Jan",
    "feb": "Feb",
    "february": "Feb",
    "mar": "Mar",
    "march": "Mar",
    "apr": "Apr",
    "april": "Apr",
    "may": "May",
    "jun": "Jun",
    "june": "Jun",
    "jul": "Jul",
    "july": "Jul",
    "aug": "Aug",
    "august": "Aug",
    "sep": "Sep",
    "sept": "Sep",
    "september": "Sep",
    "oct": "Oct",
    "october": "Oct",
    "nov": "Nov",
    "november": "Nov",
    "dec": "Dec",
    "december": "Dec",
}
MONTH_YEAR = re.compile(
    r"^(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\.?\s+(\d{4})$",
    re.I,
)
YEAR_ONLY = re.compile(r"^\d{4}$")
PRESENT = re.compile(r"^(present|current|now)$", re.I)
URL_RE = re.compile(r"(https?://[^\s]+|mailto:[^\s]+|tel:[^\s]+|(?:www\.)?(?:linkedin|github)\.com/[^\s]+)", re.I)


def collapse(text: str | None) -> str:
    if not text:
        return ""
    cleaned = MD_MARKS.sub("", text.replace("\t", " ").replace("\r", " "))
    return WHITESPACE.sub(" ", cleaned).strip()


def strip_bullet(text: str) -> str:
    value = collapse(text)
    while True:
        updated = BULLET_PREFIX.sub("", value).strip()
        if updated == value:
            return value
        value = updated


def normalize_date_token(value: str | None) -> str:
    token = collapse(value)
    if not token:
        return ""
    if PRESENT.match(token):
        return "Present"
    if YEAR_ONLY.match(token):
        return token
    match = MONTH_YEAR.match(token)
    if match:
        month = MONTHS.get(match.group(1).lower().rstrip("."), match.group(1)[:3].title())
        return f"{month} {match.group(2)}"
    return token


def format_dates(start: str | None, end: str | None = None, combined: str | None = None) -> str:
    if combined and not start and not end:
        raw = collapse(combined)
        parts = re.split(r"\s*[-\u2013\u2014]+\s*|\s+to\s+", raw, maxsplit=1, flags=re.I)
        if len(parts) == 2:
            return format_dates(parts[0], parts[1])
        return normalize_date_token(raw)
    left = normalize_date_token(start)
    right = normalize_date_token(end)
    if left and right:
        if left == right:
            return left
        return f"{left} \u2013 {right}"
    return left or right


def allowed_href(value: str | None) -> str | None:
    raw = collapse(value)
    if not raw:
        return None
    candidate = raw
    if candidate.startswith("www."):
        candidate = "https://" + candidate
    elif re.match(r"^(linkedin|github)\.com/", candidate, re.I):
        candidate = "https://" + candidate
    elif "@" in candidate and "://" not in candidate and not candidate.lower().startswith("mailto:"):
        candidate = "mailto:" + candidate
    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        return None
    if parsed.scheme.lower() in {"http", "https"} and not parsed.netloc:
        return None
    return candidate


def display_link(value: str) -> str:
    href = allowed_href(value) or collapse(value)
    label = href
    for prefix in ("https://", "http://", "mailto:", "tel:"):
        if label.lower().startswith(prefix):
            label = label[len(prefix) :]
            break
    return label.rstrip("/")


def contact_items(contact: ContactInfo) -> list[Run]:
    items: list[Run] = []
    if collapse(contact.phone):
        phone = collapse(contact.phone)
        items.append(Run(text=phone, link=allowed_href("tel:" + re.sub(r"[^\d+]", "", phone))))
    if collapse(contact.email):
        email = collapse(contact.email)
        items.append(Run(text=email, link=allowed_href("mailto:" + email)))
    seen = {item.text.lower() for item in items}
    for link in contact.links:
        label = display_link(link)
        href = allowed_href(link)
        if not label or label.lower() in seen:
            continue
        items.append(Run(text=label, link=href))
        seen.add(label.lower())
    return items


def wrap_contact_lines(items: list[Run], width: float, measure) -> list[list[Run]]:
    if not items:
        return []
    lines: list[list[Run]] = []
    current: list[Run] = []
    current_width = 0.0
    sep = " | "
    sep_width = measure(sep)
    for item in items:
        item_width = measure(item.text)
        extra = item_width if not current else sep_width + item_width
        if current and current_width + extra > width:
            lines.append(current)
            current = [item]
            current_width = item_width
            continue
        if not current and item_width > width:
            lines.append([item])
            continue
        current.append(item)
        current_width += extra
    if current:
        lines.append(current)
    return lines


def skill_groups(resume: ResumeDocument) -> list[tuple[str, str]]:
    groups: list[tuple[str, str]] = []
    unlabeled: list[str] = []
    for skill in resume.technical_skills:
        value = collapse(skill)
        if not value:
            continue
        if ":" in value:
            label, rest = value.split(":", 1)
            label, rest = collapse(label), collapse(rest)
            if label and rest:
                groups.append((label, rest))
                continue
        unlabeled.append(value)
    if unlabeled:
        groups.append(("", ", ".join(unlabeled)))
    if resume.soft_skills:
        soft = ", ".join(collapse(item) for item in resume.soft_skills if collapse(item))
        if soft:
            groups.append(("Soft Skills", soft))
    return groups


def split_certification(value: str) -> tuple[str, str]:
    text = strip_bullet(value)
    for sep in (" \u2014 ", " \u2013 ", " - ", " | "):
        if sep in text:
            left, right = text.split(sep, 1)
            if collapse(left) and collapse(right):
                return collapse(left), collapse(right)
    return text, ""


def education_secondary(credential: str, field: str | None, details: str) -> str:
    parts = [collapse(credential), collapse(field)]
    grade = ""
    detail = collapse(details)
    grade_match = re.search(r"\b(?:GPA|CGPA|Grade)[:\s]+([0-9.]+(?:\s*/\s*[0-9.]+)?)", detail, re.I)
    if grade_match:
        grade = grade_match.group(0)
    if grade:
        parts.append(grade)
    return ", ".join(part for part in parts if part)


def extract_urls(text: str) -> list[str]:
    found = []
    for match in URL_RE.findall(text or ""):
        href = allowed_href(match)
        if href:
            found.append(href)
    return found
