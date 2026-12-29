"""Structured cover-letter planning. Layout is applied later by the renderers."""

from __future__ import annotations

import re
from datetime import date

from app.generation.layout import CoverScale, content_width
from app.generation.metrics import string_width
from app.generation.model import Block, LayoutPlan, Run
from app.generation.normalize import collapse, contact_items, wrap_contact_lines
from app.generation.templates import get_template
from app.schemas import ContactInfo, ResumeDocument

GREETING_RE = re.compile(r"^dear\s+.+,$", re.I)
GREETING_PREFIX_RE = re.compile(r"^dear\s+[^,\n]+,\s*", re.I)
SIGNOFF_PHRASE = r"(?:sincerely|regards|best regards|kind regards|warm regards|thank you|thanks|yours truly|respectfully)"
SIGNOFF_RE = re.compile(rf"^{SIGNOFF_PHRASE},?$", re.I)


def is_closing_only(text: str, name: str = "") -> bool:
    cleaned = collapse(text)
    if not cleaned:
        return False
    if SIGNOFF_RE.match(cleaned):
        return True
    applicant = collapse(name)
    if applicant and re.match(rf"^{SIGNOFF_PHRASE},?\s+{re.escape(applicant)}\.?$", cleaned, re.I):
        return True
    return False


DATE_RE = re.compile(
    r"^(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4}$"
)


def letter_date(today: date | None = None) -> str:
    value = today or date.today()
    return f"{value.strftime('%B')} {value.day}, {value.year}"


def split_body_paragraphs(paragraphs: list[str], name: str = "") -> list[str]:
    cleaned: list[str] = []
    for raw in paragraphs:
        text = collapse(raw)
        text = GREETING_PREFIX_RE.sub("", text).strip()
        if not text or GREETING_RE.match(text) or is_closing_only(text, name):
            continue
        cleaned.append(text)
    if len(cleaned) == 1 and (len(cleaned[0].split()) > 40 or cleaned[0].count(".") >= 3):
        sentences = re.split(r"(?<=[.!?])\s+", cleaned[0])
        groups: list[str] = []
        current: list[str] = []
        target = max(3, min(5, max(1, len(sentences) // 2)))
        chunk = max(1, (len(sentences) + target - 1) // target)
        for sentence in sentences:
            current.append(sentence)
            if len(current) >= chunk and len(groups) < 4:
                groups.append(" ".join(current))
                current = []
        if current:
            groups.append(" ".join(current))
        cleaned = [item for item in groups if item]
    return cleaned[:5] if len(cleaned) > 5 else cleaned


def parse_legacy_letter(text: str, contact: ContactInfo) -> dict[str, object]:
    lines = [collapse(line) for line in (text or "").splitlines()]
    paragraphs: list[str] = []
    buf: list[str] = []
    greeting = ""
    recipient: list[str] = []
    subject = ""
    body_started = False

    def flush() -> None:
        nonlocal buf
        if buf:
            paragraphs.append(collapse(" ".join(buf)))
            buf = []

    skip_tokens = {
        collapse(contact.name).lower(),
        collapse(contact.email).lower(),
        collapse(contact.phone).lower(),
        collapse(contact.location).lower(),
    }
    for raw in lines:
        if not raw:
            flush()
            continue
        lowered = raw.lower()
        if lowered in skip_tokens:
            continue
        if DATE_RE.match(raw):
            continue
        if GREETING_RE.match(raw) or GREETING_PREFIX_RE.match(raw):
            flush()
            greeting_match = GREETING_PREFIX_RE.match(raw)
            greeting = (greeting_match.group(0) if greeting_match else raw).strip()
            if not greeting.endswith(","):
                greeting += ","
            remainder = GREETING_PREFIX_RE.sub("", raw).strip()
            if remainder:
                buf.append(remainder)
            body_started = True
            continue
        if raw.lower().startswith("re:"):
            subject = collapse(raw[3:])
            continue
        if is_closing_only(raw, contact.name or ""):
            flush()
            body_started = True
            continue
        if not body_started and not greeting and len(raw.split()) <= 8 and not raw.endswith("."):
            recipient.append(raw)
            continue
        buf.append(raw)
        body_started = True
    flush()
    paragraphs = [item for item in paragraphs if item and not is_closing_only(item, contact.name or "")]
    if contact.name:
        paragraphs = [item for item in paragraphs if item.lower() != collapse(contact.name).lower()]
    paragraphs = split_body_paragraphs(paragraphs, contact.name or "")
    return {
        "greeting": greeting,
        "recipient_lines": recipient,
        "subject": subject,
        "paragraphs": paragraphs,
    }


def build_cover_plan(
    *,
    text: str,
    resume: ResumeDocument | None = None,
    name: str | None = None,
    recipient_name: str | None = None,
    recipient_title: str | None = None,
    organization: str | None = None,
    address: str | None = None,
    subject: str | None = None,
    page_size: str = "letter",
    template_id: str = "professional_classic",
    scale: CoverScale | None = None,
) -> LayoutPlan:
    contact = resume.contact if resume else ContactInfo(name=name)
    if name and not contact.name:
        contact = contact.model_copy(update={"name": name})
    parsed = parse_legacy_letter(text, contact)
    template = get_template(template_id)
    family = template["family"]
    scale = scale or CoverScale(11.0, 14.5, 8.0, 54.0, 43.2)
    width = content_width(page_size, scale.margin_x) if page_size == "letter" else (
        (595.28 if page_size == "a4" else 612.0) - 2 * scale.margin_x
    )
    blocks: list[Block] = []
    tokens: list[str] = []
    links: list[str] = []

    def add(block: Block) -> None:
        blocks.append(block)
        plain = "".join(run.text for run in block.runs)
        if plain:
            tokens.append(plain)
        for run in block.runs:
            if run.link:
                links.append(run.link)

    applicant = collapse(contact.name) or collapse(name)
    if applicant:
        add(Block(kind="name", runs=[Run(text=applicant, bold=True)]))
    if collapse(contact.location):
        add(Block(kind="location", runs=[Run(text=collapse(contact.location))]))
    items = contact_items(contact)
    if items:
        def measure(value: str) -> float:
            from app.generation.fonts import face_name

            return string_width(value, face_name(family), scale.contact)

        for line in wrap_contact_lines(items, width, measure):
            runs: list[Run] = []
            for index, item in enumerate(line):
                if index:
                    runs.append(Run(text=" | "))
                runs.append(item)
            add(Block(kind="contact", runs=runs))
    if blocks:
        blocks[-1].space_after = 4.0
        add(Block(kind="rule", runs=[], space_after=12.0))

    add(Block(kind="cover_date", runs=[Run(text=letter_date())], space_after=scale.gap))

    supplied = [
        collapse(recipient_name),
        collapse(recipient_title),
        collapse(organization),
        collapse(address),
    ]
    recipient_lines = [item for item in supplied if item] or list(parsed.get("recipient_lines") or [])
    # Drop leftover header-like lines that duplicate the applicant.
    recipient_lines = [
        line
        for line in recipient_lines
        if collapse(str(line)).lower() not in {applicant.lower(), collapse(contact.email).lower()}
    ]
    for line in recipient_lines:
        add(Block(kind="cover_line", runs=[Run(text=str(line))], space_after=0))
    if recipient_lines:
        blocks[-1].space_after = scale.gap

    subject_text = collapse(subject) or collapse(str(parsed.get("subject") or ""))
    if subject_text:
        add(
            Block(
                kind="cover_subject",
                runs=[Run(text="Re: ", bold=True), Run(text=subject_text)],
                space_after=scale.gap,
            )
        )

    greeting = collapse(str(parsed.get("greeting") or ""))
    recipient_for_greeting = collapse(recipient_name)
    if recipient_for_greeting:
        greeting = f"Dear {recipient_for_greeting},"
    elif not greeting:
        greeting = "Dear Hiring Manager,"
    elif "hiring manager" not in greeting.lower() and not recipient_for_greeting:
        # Keep a supplied greeting only when it already exists in the letter.
        greeting = greeting if greeting.endswith(",") else greeting + ","
    add(Block(kind="cover_greeting", runs=[Run(text=greeting)], space_after=scale.gap))

    raw_paragraphs = parsed.get("paragraphs")
    paragraphs = (
        [collapse(item) for item in raw_paragraphs if isinstance(item, str) and collapse(item)]
        if isinstance(raw_paragraphs, list)
        else []
    )
    if not paragraphs:
        fallback = collapse(GREETING_PREFIX_RE.sub("", text or ""))
        if fallback:
            paragraphs = split_body_paragraphs([fallback], applicant)
    for para in paragraphs:
        add(Block(kind="cover_body", runs=[Run(text=para)], space_after=scale.gap))

    add(Block(kind="cover_signoff", runs=[Run(text="Sincerely,")], space_after=0, keep_with_next=True))
    if applicant:
        add(Block(kind="cover_signname", runs=[Run(text=applicant, bold=True)], space_before=0))

    return LayoutPlan(
        blocks=blocks,
        title=applicant or "Cover letter",
        page_size=page_size,
        kind="cover",
        expected_tokens=tokens,
        links=list(dict.fromkeys(links)),
    )
