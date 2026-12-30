from __future__ import annotations

import io

import pytest
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from app.analysis.jd_analyzer import analyze_job_description
from app.generation.documents import fit_resume
from app.parsing.extract import extract_pdf
from app.parsing.resume_parser import parse_resume_text
from app.pipeline.orchestrator import optimize_resume
from app.pipeline.tailor import deterministic_tailor
from app.schemas import JobDescription, Requirement
from app.scoring.ats import score_document, skill_mentioned


def _latex_pdf() -> bytes:
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=(612, 792))
    page.setFont("Times-Bold", 22)
    page.drawString(48, 740, "Manoj Kumar")
    page.setFont("Times-Roman", 11)
    page.drawString(48, 720, "Software Engineer")
    page.drawString(48, 706, "Webpage: manoj.example")
    page.drawRightString(564, 740, "Email: manoj@example.com")
    page.drawRightString(564, 724, "Github: manoj2601")
    page.drawRightString(564, 708, "Mobile: +91-98765 43210")

    page.setFont("Times-Bold", 12)
    page.drawString(48, 670, "EDUCATION")
    page.setFont("Times-Roman", 11)
    page.drawString(48, 652, "Indian Institute of Technology Delhi")
    page.drawRightString(564, 652, "New Delhi")
    page.setFont("Times-Italic", 11)
    page.drawString(48, 638, "B.Tech. and M.Tech. (dual) - Computer Science; CGPA: 8.25")
    page.drawRightString(564, 638, "Jul 2018 - May 2023")
    page.setFont("Times-Roman", 11)
    page.drawString(48, 618, "Rajasthan Board of Secondary Education")
    page.drawRightString(564, 618, "Jaipur")
    page.setFont("Times-Italic", 11)
    page.drawString(48, 604, "12th: 98.20%  10th: 93.50%")
    page.drawRightString(564, 604, "2016 - 2018")

    page.setFont("Times-Bold", 12)
    page.drawString(48, 570, "WORK EXPERIENCE")
    page.setFont("Times-Roman", 11)
    page.drawString(48, 552, "Zomato Pvt. Ltd")
    page.drawRightString(564, 552, "Head Office, Gurgaon")
    page.setFont("Times-Italic", 11)
    page.drawString(48, 538, "Software Engineering Intern (Go, Python)")
    page.drawRightString(564, 538, "Jan 2023 - Jun 2023")
    page.setFont("Times-Roman", 11)
    page.drawString(64, 520, "o Built delivery assignment checks in Go.")

    page.setFont("Times-Bold", 12)
    page.drawString(48, 486, "RELEVANT PROJECTS")
    page.setFont("Times-Roman", 11)
    page.drawString(48, 468, "Campus Delivery System")
    page.drawRightString(564, 468, "IIT Delhi")
    page.setFont("Times-Italic", 11)
    page.drawString(48, 454, "M.Tech. Project: Prof. Rao")
    page.drawRightString(564, 454, "Jan 2022 - May 2022")
    page.save()
    return buffer.getvalue()


def test_latex_pdf_parses_columns_without_header_garbage() -> None:
    extracted = extract_pdf(_latex_pdf())
    resume = parse_resume_text(extracted.text, source_format="pdf", extraction=extracted)
    assert resume.contact.name == "Manoj Kumar"
    assert resume.contact.email == "manoj@example.com"
    assert resume.contact.phone and "98765" in resume.contact.phone
    assert any("manoj2601" in link for link in resume.contact.links)
    assert resume.summary == ""
    assert "Software Engineer Github" not in (resume.contact.name or "")
    assert resume.education
    schools = " ".join(item.school + " " + item.credential for item in resume.education)
    assert "Indian Institute of Technology Delhi" in schools
    assert "Rajasthan Board" in schools
    assert resume.experience
    job = resume.experience[0]
    assert "Zomato" in job.employer
    assert "Gurgaon" in (job.location or "")
    assert "Intern" in job.title
    assert "Head OfficeGurgaon" not in job.title + job.employer
    assert job.bullets and not job.bullets[0].startswith(("o", "•"))
    assert resume.projects
    assert resume.projects[0].name == "Campus Delivery System"
    assert "IIT DelhiM.Tech" not in resume.projects[0].name


@pytest.mark.asyncio
async def test_optimized_score_rises_when_evidenced_skill_is_listed() -> None:
    resume = parse_resume_text(
        "Asha Example\nasha.example@example.com\n\n"
        "Skills\nPython\n\n"
        "Experience\nIntern at Acme\n2024 - 2025\n- Built APIs with FastAPI.\n"
    )
    jd = "Required: Python, FastAPI."
    before = score_document(resume, jd)
    result = await optimize_resume(resume=resume, jd_text=jd, provider=None)
    after = result["optimized"]["score"]
    assert any(skill.lower() == "fastapi" for skill in result["optimized"]["resume"]["technical_skills"])
    assert after["total"] > before.total
    assert after["subscores"]["technical_skills"] > before.subscores.technical_skills


def test_rendered_latex_resume_keeps_dates_separate() -> None:
    extracted = extract_pdf(_latex_pdf())
    resume = parse_resume_text(extracted.text, source_format="pdf", extraction=extracted)
    rendered = fit_resume(resume, "professional_classic")
    text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(rendered["pdf"])).pages)
    assert "Manoj Kumar" in text
    assert "gPRJan" not in text.replace(" ", "")
    assert "Jan 2023" in text or "2023" in text


def test_pipe_title_employer_keeps_single_column_roles() -> None:
    resume = parse_resume_text(
        "Asha Example\nasha@example.com\n\n"
        "Experience\nSoftware Engineer | Acme Corp\nJan 2020 - Present\n- Built APIs.\n"
    )
    job = resume.experience[0]
    assert job.title == "Software Engineer"
    assert job.employer == "Acme Corp"
    assert job.location in {None, ""}


def test_comma_title_employer_keeps_single_column_roles() -> None:
    resume = parse_resume_text(
        "Asha Example\nasha@example.com\n\n"
        "Experience\nFrontend Developer, Acme Corp\nJan 2020 - Present\n- Built UI.\n"
    )
    job = resume.experience[0]
    assert job.title == "Frontend Developer"
    assert job.employer == "Acme Corp"


def test_education_keeps_cgpa_after_pipe() -> None:
    resume = parse_resume_text(
        "Asha Example\nasha@example.com\n\n"
        "Education\nExample University\nB.Tech Computer Science | CGPA: 8.5\n"
    )
    assert resume.education
    item = resume.education[0]
    blob = f"{item.credential} {item.school} {item.details}"
    assert "Example University" in item.school
    assert "B.Tech" in item.credential
    assert "8.5" in blob
    assert "CGPA" in blob.upper()


def test_unlabeled_summary_after_contact_header_is_kept() -> None:
    resume = parse_resume_text(
        "Asha Example\n"
        "asha@example.com | 415-555-0199 | Austin, TX\n\n"
        "Backend engineer who builds APIs and data services.\n\n"
        "Skills\nPython\n"
    )
    assert "Backend engineer who builds APIs" in resume.summary
    assert "asha@example.com" not in resume.summary
    assert "415-555-0199" not in resume.summary


def test_deterministic_tailor_does_not_add_substring_skills() -> None:
    resume = parse_resume_text(
        "Asha Example\nasha@example.com\n\n"
        "Skills\nJavaScript, MySQL, C++, Google Cloud\n\n"
        "Experience\nIntern at Acme\n2024 - 2025\n"
        "- Built apps with JavaScript and MySQL. Used C++ at Google.\n"
    )
    jd = analyze_job_description("Required: Java, SQL, Go, R.")
    tailored = deterministic_tailor(resume, jd)
    added = {skill.lower() for skill in tailored.document.technical_skills} - {
        skill.lower() for skill in resume.technical_skills
    }
    assert "java" not in added
    assert "sql" not in added
    assert "go" not in added
    assert "r" not in added
    assert not skill_mentioned("java", "JavaScript")
    assert not skill_mentioned("sql", "MySQL")
    assert not skill_mentioned("go", "Google Cloud")
    assert not skill_mentioned("c", "C++")
    assert not skill_mentioned("r", "React reporting")
    c_jd = JobDescription(
        raw_text="Required: C",
        requirements=[Requirement(text="c", category="mandatory", kind="language", stated=True)],
    )
    c_tailored = deterministic_tailor(resume, c_jd)
    assert all(skill.lower() != "c" for skill in c_tailored.document.technical_skills)
