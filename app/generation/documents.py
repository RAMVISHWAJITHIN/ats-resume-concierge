"""Generate Markdown, TXT, PDF, and DOCX resumes and cover letters."""

from __future__ import annotations

import io
import re

from docx import Document
from docx.shared import Inches, Pt
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.generation.templates import get_template, section_order
from app.parsing.resume_parser import resume_to_markdown
from app.schemas import ResumeDocument


def markdown_to_plain(markdown: str) -> str:
    text = re.sub(r"^#+\s*", "", markdown, flags=re.M)
    text = text.replace("**", "")
    return text.strip() + "\n"


def render_markdown(resume: ResumeDocument, template_id: str = "professional_classic") -> str:
    # Keep a single-column, heading-based markdown representation.
    _ = section_order(template_id)
    return resume_to_markdown(resume)


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def generate_pdf(resume: ResumeDocument, template_id: str = "professional_classic") -> bytes:
    template = get_template(template_id)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
        title=resume.contact.name or "Resume",
    )
    styles = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "Name",
        parent=styles["Heading1"],
        fontName=template["font"] if template["font"] != "Courier" else "Courier-Bold",
        fontSize=16,
        leading=20,
        textColor=template["accent"],
        spaceAfter=4,
    )
    heading_style = ParagraphStyle(
        "Section",
        parent=styles["Heading2"],
        fontName="Times-Bold" if "Times" in template["font"] else "Helvetica-Bold",
        fontSize=12,
        leading=15,
        spaceBefore=10,
        spaceAfter=4,
        textColor=template["accent"],
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["BodyText"],
        fontName=template["font"] if template["font"] != "Courier" else "Courier",
        fontSize=10,
        leading=13,
    )
    story = []
    if resume.contact.name:
        story.append(Paragraph(_escape(resume.contact.name), name_style))
    contact_bits = [
        bit
        for bit in [resume.contact.email, resume.contact.phone, resume.contact.location, *resume.contact.links]
        if bit
    ]
    if contact_bits:
        story.append(Paragraph(_escape(" | ".join(contact_bits)), body_style))
    story.append(Spacer(1, 8))

    markdown = render_markdown(resume, template_id)
    seen_section = False
    for line in markdown.splitlines():
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            seen_section = True
            story.append(Paragraph(_escape(line[3:]), heading_style))
        elif not seen_section:
            continue
        elif line.startswith("- "):
            story.append(Paragraph("• " + _escape(line[2:]), body_style))
        elif line.strip():
            story.append(Paragraph(_escape(line.replace("**", "")), body_style))
        else:
            story.append(Spacer(1, 4))
    doc.build(story)
    pdf = buffer.getvalue()
    validate_pdf(pdf, resume)
    return pdf


def generate_docx(resume: ResumeDocument, template_id: str = "professional_classic") -> bytes:
    _ = get_template(template_id)
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    if resume.contact.name:
        document.add_heading(resume.contact.name, level=0)
    contact_bits = [
        bit
        for bit in [resume.contact.email, resume.contact.phone, resume.contact.location, *resume.contact.links]
        if bit
    ]
    if contact_bits:
        document.add_paragraph(" | ".join(contact_bits))

    markdown = render_markdown(resume, template_id)
    seen_section = False
    for line in markdown.splitlines():
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            seen_section = True
            document.add_heading(line[3:], level=1)
        elif not seen_section:
            continue
        elif line.startswith("- "):
            document.add_paragraph(line[2:], style="List Bullet")
        elif line.strip():
            document.add_paragraph(line.replace("**", ""))
    buffer = io.BytesIO()
    document.save(buffer)
    data = buffer.getvalue()
    validate_docx(data, resume)
    return data


def generate_cover_letter_pdf(text: str, name: str | None = None) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=LETTER, leftMargin=inch, rightMargin=inch, topMargin=inch, bottomMargin=inch)
    styles = getSampleStyleSheet()
    story = []
    if name:
        story.append(Paragraph(_escape(name), styles["Heading1"]))
    for para in text.split("\n\n"):
        if para.strip():
            story.append(Paragraph(_escape(para.strip()).replace("\n", "<br/>"), styles["BodyText"]))
            story.append(Spacer(1, 8))
    doc.build(story)
    return buffer.getvalue()


def generate_cover_letter_docx(text: str, name: str | None = None) -> bytes:
    document = Document()
    if name:
        document.add_heading(name, level=0)
    for para in text.split("\n\n"):
        if para.strip():
            document.add_paragraph(para.strip())
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def validate_pdf(pdf_bytes: bytes, resume: ResumeDocument) -> None:
    if not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("Generated PDF is invalid.")
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    extracted = "\n".join((page.extract_text() or "") for page in reader.pages)
    if resume.contact.name and resume.contact.name.split()[0] not in extracted:
        raise ValueError("Generated PDF is missing the candidate name.")
    if resume.experience and resume.experience[0].title:
        token = resume.experience[0].title.split()[0]
        if token and token not in extracted:
            raise ValueError("Generated PDF appears to be missing experience content.")


def validate_docx(docx_bytes: bytes, resume: ResumeDocument) -> None:
    document = Document(io.BytesIO(docx_bytes))
    text = "\n".join(p.text for p in document.paragraphs)
    if resume.contact.name and resume.contact.name not in text:
        raise ValueError("Generated DOCX is missing the candidate name.")
    if not text.strip():
        raise ValueError("Generated DOCX is empty.")
