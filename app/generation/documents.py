"""Generate Markdown, TXT, PDF, and DOCX resumes and cover letters."""

from __future__ import annotations

import io
import re
from typing import Any

from pypdf import PdfReader

from app.generation.cover import build_cover_plan
from app.generation.docx_render import render_docx
from app.generation.layout import COVER_TIERS, TIERS, assert_floors, with_footer_margin
from app.generation.pdf_render import render_pdf
from app.generation.plan import build_resume_plan
from app.generation.quality import inspect_docx_text, inspect_pdf
from app.generation.templates import get_template, section_order
from app.parsing.resume_parser import resume_to_markdown
from app.schemas import ResumeDocument


def markdown_to_plain(markdown: str) -> str:
    text = re.sub(r"^#+\s*", "", markdown, flags=re.M)
    text = text.replace("**", "")
    return text.strip() + "\n"


def render_markdown(resume: ResumeDocument, template_id: str = "professional_classic") -> str:
    _ = section_order(template_id)
    return resume_to_markdown(resume)


def _page_count(pdf_bytes: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf_bytes)).pages)


def _render_resume_pair(
    resume: ResumeDocument,
    template_id: str,
    page_size: str,
    tier_index: int,
    multipage: bool,
) -> tuple[bytes, bytes, dict[str, Any], Any]:
    tier = with_footer_margin(TIERS[tier_index], multipage)
    assert_floors(tier)
    plan = build_resume_plan(resume, template_id, tier, page_size)
    pdf = render_pdf(plan, template_id, tier=tier)
    pages = _page_count(pdf)
    docx = render_docx(plan, template_id, tier=tier, multipage=pages > 1 or multipage)
    report = inspect_pdf(pdf, plan, margin=tier.margin, page_name=page_size)
    if not report.get("passed"):
        # Keep the report honest: a broken or empty PDF cannot be marked valid.
        report["passed"] = False
    report["tier"] = tier.index
    report["template_id"] = template_id
    report["docx_text"] = inspect_docx_text(docx)
    return pdf, docx, report, plan


def fit_resume(
    resume: ResumeDocument,
    template_id: str = "professional_classic",
    page_size: str = "letter",
) -> dict[str, Any]:
    get_template(template_id)
    chosen = None
    for index in range(4):
        pdf, docx, report, plan = _render_resume_pair(resume, template_id, page_size, index, False)
        if report["page_count"] == 1:
            chosen = (pdf, docx, report, plan)
            break
    if chosen is None:
        pdf, docx, report, plan = _render_resume_pair(resume, template_id, page_size, 0, True)
        if report["page_count"] > 1 and report.get("last_page_fill", 1) < 0.20:
            for index in range(1, 4):
                cand_pdf, cand_docx, cand_report, cand_plan = _render_resume_pair(
                    resume, template_id, page_size, index, True
                )
                if cand_report["page_count"] < report["page_count"]:
                    pdf, docx, report, plan = cand_pdf, cand_docx, cand_report, cand_plan
                    break
        chosen = (pdf, docx, report, plan)
    pdf, docx, report, plan = chosen
    report["kind"] = "resume"
    return {"pdf": pdf, "docx": docx, "validation": report, "plan": plan}


def generate_pdf(
    resume: ResumeDocument,
    template_id: str = "professional_classic",
    page_size: str = "letter",
) -> bytes:
    result = fit_resume(resume, template_id, page_size)
    validate_pdf(result["pdf"], resume)
    return result["pdf"]


def generate_docx(
    resume: ResumeDocument,
    template_id: str = "professional_classic",
    page_size: str = "letter",
) -> bytes:
    result = fit_resume(resume, template_id, page_size)
    validate_docx(result["docx"], resume)
    return result["docx"]


def preview_resume(
    resume: ResumeDocument,
    template_id: str = "professional_classic",
    page_size: str = "letter",
) -> dict[str, Any]:
    result = fit_resume(resume, template_id, page_size)
    validation = dict(result["validation"])
    validation.pop("extracted", None)
    validation.pop("docx_text", None)
    return {
        "pdf": result["pdf"],
        "docx": result["docx"],
        "page_count": validation.get("page_count", 0),
        "validation": validation,
        "template_id": template_id,
    }


def _fit_cover(
    text: str,
    *,
    name: str | None,
    resume: ResumeDocument | None,
    page_size: str,
    template_id: str,
    recipient_name: str | None = None,
    recipient_title: str | None = None,
    organization: str | None = None,
    address: str | None = None,
    subject: str | None = None,
) -> dict[str, Any]:
    last = None
    for scale in COVER_TIERS:
        plan = build_cover_plan(
            text=text,
            resume=resume,
            name=name,
            recipient_name=recipient_name,
            recipient_title=recipient_title,
            organization=organization,
            address=address,
            subject=subject,
            page_size=page_size,
            template_id=template_id,
            scale=scale,
        )
        pdf = render_pdf(plan, template_id, cover=scale)
        pages = _page_count(pdf)
        docx = render_docx(plan, template_id, cover=scale, multipage=pages > 1)
        report = inspect_pdf(pdf, plan, margin=min(scale.margin_x, scale.margin_y), page_name=page_size)
        last = {"pdf": pdf, "docx": docx, "validation": report, "plan": plan, "scale": scale}
        if pages == 1:
            return last
    assert last is not None
    default = COVER_TIERS[0]
    plan = build_cover_plan(
        text=text,
        resume=resume,
        name=name,
        recipient_name=recipient_name,
        recipient_title=recipient_title,
        organization=organization,
        address=address,
        subject=subject,
        page_size=page_size,
        template_id=template_id,
        scale=default,
    )
    pdf = render_pdf(plan, template_id, cover=default)
    pages = _page_count(pdf)
    docx = render_docx(plan, template_id, cover=default, multipage=pages > 1)
    report = inspect_pdf(pdf, plan, margin=min(default.margin_x, default.margin_y), page_name=page_size)
    return {"pdf": pdf, "docx": docx, "validation": report, "plan": plan, "scale": default}


def generate_cover_letter_pdf(
    text: str,
    name: str | None = None,
    resume: ResumeDocument | None = None,
    page_size: str = "letter",
    **kwargs: Any,
) -> bytes:
    return _fit_cover(text, name=name, resume=resume, page_size=page_size, template_id="professional_classic", **kwargs)[
        "pdf"
    ]


def generate_cover_letter_docx(
    text: str,
    name: str | None = None,
    resume: ResumeDocument | None = None,
    page_size: str = "letter",
    **kwargs: Any,
) -> bytes:
    return _fit_cover(text, name=name, resume=resume, page_size=page_size, template_id="professional_classic", **kwargs)[
        "docx"
    ]


def preview_cover_letter(
    text: str,
    name: str | None = None,
    resume: ResumeDocument | None = None,
    page_size: str = "letter",
    **kwargs: Any,
) -> dict[str, Any]:
    result = _fit_cover(text, name=name, resume=resume, page_size=page_size, template_id="professional_classic", **kwargs)
    validation = dict(result["validation"])
    validation.pop("extracted", None)
    return {
        "pdf": result["pdf"],
        "docx": result["docx"],
        "page_count": validation.get("page_count", 0),
        "validation": validation,
    }


def validate_pdf(pdf_bytes: bytes, resume: ResumeDocument) -> None:
    if not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("Generated PDF is invalid.")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    extracted = "\n".join((page.extract_text() or "") for page in reader.pages)
    if resume.contact.name and resume.contact.name.split()[0] not in extracted:
        raise ValueError("Generated PDF is missing the candidate name.")
    if resume.experience and resume.experience[0].title:
        token = resume.experience[0].title.split()[0]
        if token and token not in extracted:
            raise ValueError("Generated PDF appears to be missing experience content.")


def validate_docx(docx_bytes: bytes, resume: ResumeDocument) -> None:
    text = inspect_docx_text(docx_bytes)
    if resume.contact.name and resume.contact.name not in text:
        raise ValueError("Generated DOCX is missing the candidate name.")
    if not text.strip():
        raise ValueError("Generated DOCX is empty.")
