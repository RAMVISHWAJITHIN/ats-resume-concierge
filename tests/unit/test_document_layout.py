from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfReader

from app.generation.documents import (
    fit_resume,
    generate_cover_letter_docx,
    generate_cover_letter_pdf,
    preview_cover_letter,
)
from app.generation.layout import MIN_CONTENT_FONT, TIERS
from app.generation.sample import SAMPLE_RESUME
from app.generation.templates import list_templates
from app.schemas import ContactInfo, EducationItem, ExperienceItem, ProjectItem, ResumeDocument

ROOT = Path(__file__).resolve().parents[2]


def _resume(**kwargs) -> ResumeDocument:
    base = SAMPLE_RESUME.model_copy(deep=True)
    for key, value in kwargs.items():
        setattr(base, key, value)
    return base


CASES = {
    "fresher": _resume(
        contact=ContactInfo(name="Priya Shah", email="priya.shah@example.com", phone="415-555-0199", location="Austin, TX"),
        summary="Recent computer science graduate seeking a junior software role.",
        technical_skills=["Python", "Java", "SQL", "Git"],
        soft_skills=["Communication"],
        experience=[
            ExperienceItem(
                title="Software Engineering Intern",
                employer="Campus Labs",
                start="May 2025",
                end="Aug 2025",
                bullets=["Developed internal dashboards for student services.", "Supported bug fixes in a Python Flask app."],
            )
        ],
        projects=[ProjectItem(name="Course Planner", bullets=["Built a course planner with Python and SQL."])],
        education=[EducationItem(school="University of Texas", credential="B.S.", field="Computer Science", dates="2025")],
        certifications=[],
        achievements=[],
    ),
    "experienced": SAMPLE_RESUME,
    "two_page": _resume(
        experience=[
            ExperienceItem(
                title=f"Engineer {index}",
                employer=f"Company {index}",
                location="Seattle, WA",
                start="Jan 2014",
                end="Dec 2015",
                bullets=[
                    f"Delivered backend service {index} with documented ownership of design and rollout.",
                    f"Improved reliability of service {index} using monitoring already described on the resume.",
                    f"Wrote internal notes for service {index} so later engineers could maintain it.",
                    f"Partnered with support on service {index} incidents using the existing on-call process.",
                ],
            )
            for index in range(1, 9)
        ]
    ),
    "long_projects": _resume(
        projects=[
            ProjectItem(
                name="Regional Analytics Workbench",
                description="A long project description that explains the problem, the approach, and the outcome using only facts supplied for this synthetic fixture, including data cleanup, reporting, and handoff notes for later maintainers.",
                bullets=[
                    "Built ingestion jobs for weekly extracts.",
                    "Documented the reporting steps for the next maintainer.",
                ],
                technologies=["Python", "SQL", "Airflow"],
            )
        ]
    ),
    "certs": _resume(
        certifications=[
            "AWS Cloud Practitioner — Amazon",
            "CKAD — CNCF",
            "Professional Scrum Master — Scrum.org",
            "Google Data Analytics — Google",
        ]
    ),
    "missing_optional": ResumeDocument(
        contact=ContactInfo(name="Sam Patel", email="sam.patel@example.com"),
        summary="Teacher moving into instructional design.",
        technical_skills=["Curriculum design"],
        experience=[ExperienceItem(title="High School Teacher", employer="Lincoln High", bullets=["Designed lesson plans."])],
        education=[EducationItem(credential="B.A. English", dates="2016")],
    ),
    "long_titles": _resume(
        experience=[
            ExperienceItem(
                title="Senior Staff Software Engineer, Platform Reliability and Developer Experience",
                employer="Northwind Analytics International Holdings and Logistics Corporation",
                location="Oakland, CA",
                start="Jan 2022",
                end="Present",
                bullets=["Developed FastAPI services for order processing."],
            )
        ]
    ),
    "wrapping_bullets": _resume(
        experience=[
            ExperienceItem(
                title="Software Engineer",
                employer="Northwind Analytics",
                start="Jan 2022",
                end="Present",
                bullets=[
                    "Developed FastAPI services for order processing across multiple regions while coordinating with product, design, and support teams to keep weekly reporting accurate and on schedule for stakeholders."
                ],
            )
        ]
    ),
    "special_chars": _resume(
        contact=ContactInfo(
            name="José Álvarez",
            email="jose.alvarez@example.com",
            phone="415-555-0100",
            location="San José, CA",
            links=["https://github.com/josealvarez"],
        ),
        summary="Engineer who works with naïve Bayes models, C++, and résumé parsing.",
        projects=[
            ProjectItem(
                name="Parser",
                bullets=["Published notes at https://example.com/parser-notes."],
                links=["https://example.com/parser"],
            )
        ],
    ),
    "education_formats": _resume(
        education=[
            EducationItem(school="City College", credential="", dates="2018"),
            EducationItem(credential="Diploma in Design", dates="2019 - 2020"),
            EducationItem(school="State University", credential="B.S.", field="Mathematics", dates="Expected 2027"),
            EducationItem(school="Online Institute", credential="Certificate", field="Data Analysis", dates="2021", details="Completed with distinction"),
        ]
    ),
}


def _pdf_items(pdf_bytes: bytes) -> list[dict]:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    items = []
    for page in reader.pages:
        def visitor(text, cm, tm, font_dict, font_size, _items=items):
            if text and str(text).strip():
                _items.append(
                    {
                        "text": text,
                        "x": float(cm[4]) + float(tm[4]),
                        "y": float(cm[5]) + float(tm[5]),
                        "size": float(font_size or 0),
                    }
                )

        page.extract_text(visitor_text=visitor)
    return items


def _extract(pdf_bytes: bytes) -> str:
    return "\n".join((page.extract_text() or "") for page in PdfReader(io.BytesIO(pdf_bytes)).pages)


def _docx_to_pdf(docx_bytes: bytes) -> bytes | None:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "resume.docx"
        src.write_bytes(docx_bytes)
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
            check=True,
            capture_output=True,
        )
        return (Path(tmp) / "resume.pdf").read_bytes()


def _assert_resume_quality(resume: ResumeDocument, template_id: str = "professional_classic") -> dict:
    result = fit_resume(resume, template_id)
    pdf = result["pdf"]
    docx = result["docx"]
    report = result["validation"]
    extracted = _extract(pdf)
    assert pdf.startswith(b"%PDF")
    assert report["page_count"] >= 1
    if resume.contact.name:
        assert resume.contact.name.split()[0] in extracted
    items = _pdf_items(pdf)
    assert items
    content_sizes = [item["size"] for item in items if not str(item["text"]).startswith("Page ")]
    assert min(content_sizes) >= MIN_CONTENT_FONT - 0.05
    bullets = [item for item in items if item["text"].strip() == "•"]
    if bullets:
        xs = [round(item["x"], 1) for item in bullets]
        assert max(xs) - min(xs) <= 1.5
    dates = [item for item in items if " \u2013 " in item["text"] or item["text"].strip().isdigit()]
    if len(dates) >= 2:
        # Right-hand dates share a common edge within a small tolerance after measuring start x.
        assert max(item["x"] for item in dates) - min(item["x"] for item in dates) < 80
    blank = [page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages]
    assert all(text.strip() for text in blank)
    document = Document(io.BytesIO(docx))
    docx_text = "\n".join(p.text for p in document.paragraphs)
    if resume.contact.name:
        assert resume.contact.name in docx_text
    converted = _docx_to_pdf(docx)
    if converted:
        pdf_pages = len(PdfReader(io.BytesIO(pdf)).pages)
        docx_pages = len(PdfReader(io.BytesIO(converted)).pages)
        assert pdf_pages == docx_pages
        pdf_heads = [line.strip() for line in extracted.splitlines() if line.strip().isupper()]
        docx_heads = [line.strip() for line in _extract(converted).splitlines() if line.strip().isupper()]
        assert set(pdf_heads) & set(docx_heads) or pdf_heads[:2] == docx_heads[:2]
    return result


@pytest.mark.parametrize("case_id", list(CASES))
def test_resume_layout_cases(case_id: str) -> None:
    _assert_resume_quality(CASES[case_id])


def test_cover_letter_full_and_missing_recipient() -> None:
    full = preview_cover_letter(
        "I am applying for the Software Engineer role. My background includes Python and FastAPI.\n\nThank you for your consideration.",
        resume=SAMPLE_RESUME,
        recipient_name="Alex Chen",
        recipient_title="Hiring Manager",
        organization="Northwind Analytics",
        address="100 Market Street",
        subject="Software Engineer application",
    )
    missing = preview_cover_letter(
        "I am applying for the Software Engineer role.\n\nThank you for your consideration.",
        resume=SAMPLE_RESUME,
    )
    full_text = _extract(full["pdf"])
    missing_text = _extract(missing["pdf"])
    assert "Alex Chen" in full_text
    assert "Dear Alex Chen" in full_text
    assert "Dear Hiring Manager" in missing_text
    assert "Northwind Analytics" not in missing_text or "Jordan Hale" in missing_text
    assert generate_cover_letter_pdf("Dear Hiring Manager,\n\nHello.", resume=SAMPLE_RESUME).startswith(b"%PDF")
    assert generate_cover_letter_docx("Dear Hiring Manager,\n\nHello.", resume=SAMPLE_RESUME)[:2] == b"PK"
    converted = _docx_to_pdf(full["docx"])
    if converted:
        assert len(PdfReader(io.BytesIO(converted)).pages) == full["page_count"]


def test_templates_share_geometry_but_differ() -> None:
    extracts = {}
    for item in list_templates():
        result = fit_resume(SAMPLE_RESUME, item["id"])
        extracts[item["id"]] = _extract(result["pdf"])
        items = _pdf_items(result["pdf"])
        lefts = [entry["x"] for entry in items if entry["text"].strip() in {"SUMMARY", "Summary", "EXPERIENCE", "Experience"}]
        if lefts:
            assert min(lefts) >= TIERS[0].margin - 2.5
    assert extracts["fresh_graduate"] != extracts["professional_classic"]
    assert extracts["technical_developer"] != extracts["executive"]
    assert "TECHNICAL SKILLS" in extracts["professional_classic"] or "Technical Skills" in extracts["academic"]


def test_sample_fixture_is_synthetic() -> None:
    assert SAMPLE_RESUME.contact.email.endswith("@example.com")
    assert SAMPLE_RESUME.contact.name == "Jordan Hale"
