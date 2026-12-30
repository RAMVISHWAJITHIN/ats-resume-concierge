"""PII detection. High-risk identifiers are redacted; resume contact fields are kept."""

from __future__ import annotations

import re
from dataclasses import dataclass

SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CREDIT_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
PASSPORT_RE = re.compile(r"\b(?:passport(?:\s*(?:no|number|#))?[:\s]*)[A-Z0-9]{6,9}\b", re.I)
BANK_RE = re.compile(r"\b(?:routing|account)\s*(?:number|#)?[:\s]*\d{6,17}\b", re.I)
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
PHONE_RE = re.compile(
    r"(?<!\w)(?:"
    r"\+\d{1,3}[\s.-]*\d{2,5}[\s.-]*\d{3,5}(?:[\s.-]*\d{2,5})?"
    r"|(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}"
    r"|(?:\+91[\s.-]*|0)?[6-9]\d{4}[\s.-]?\d{5}"
    r")(?!\w)"
)


@dataclass
class PiiFinding:
    kind: str
    value: str
    high_risk: bool


def find_pii(text: str) -> list[PiiFinding]:
    findings: list[PiiFinding] = []
    for match in SSN_RE.finditer(text):
        findings.append(PiiFinding("ssn", match.group(0), True))
    for match in CREDIT_CARD_RE.finditer(text):
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19 and not SSN_RE.fullmatch(match.group(0)):
            findings.append(PiiFinding("payment_card", match.group(0), True))
    for match in PASSPORT_RE.finditer(text):
        findings.append(PiiFinding("passport", match.group(0), True))
    for match in BANK_RE.finditer(text):
        findings.append(PiiFinding("bank", match.group(0), True))
    for match in EMAIL_RE.finditer(text):
        findings.append(PiiFinding("email", match.group(0), False))
    for match in PHONE_RE.finditer(text):
        findings.append(PiiFinding("phone", match.group(0), False))
    return findings


def redact_high_risk_pii(text: str) -> str:
    """Redact identifiers that should never appear on a resume or in model prompts."""
    redacted = SSN_RE.sub("[REDACTED_SSN]", text)
    redacted = PASSPORT_RE.sub("[REDACTED_PASSPORT]", redacted)
    redacted = BANK_RE.sub("[REDACTED_BANK]", redacted)

    def _card(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        if 13 <= len(digits) <= 19:
            return "[REDACTED_PAYMENT_CARD]"
        return match.group(0)

    return CREDIT_CARD_RE.sub(_card, redacted)


def strip_contact_for_model(text: str) -> str:
    """Remove email and phone before a prompt is sent to Gemini."""
    redacted = EMAIL_RE.sub("[contact email removed]", text)
    return PHONE_RE.sub("[contact phone removed]", redacted)


def redact_for_logs(text: str) -> str:
    """Never write document contents to logs; this helper is for accidental snippets."""
    redacted = redact_high_risk_pii(text)
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", redacted)
    redacted = PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    return redacted
