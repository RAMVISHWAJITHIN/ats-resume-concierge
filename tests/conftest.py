from __future__ import annotations

import io
import os

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from reportlab.pdfgen import canvas

from app.api import create_app
from app.config import get_settings
from app.pipeline.jobs import jobs
from app.security.rate_limit import limiter

FRESH_GRAD = """Priya Shah
priya.shah@example.com | 415-555-0199 | Austin, TX

Professional Summary
Recent computer science graduate seeking a junior software role.

Skills
Python, Java, SQL, Git, Communication

Experience
Software Engineering Intern at Campus Labs
May 2025 - Aug 2025
- Worked on internal dashboards for student services.
- Helped with bug fixes in a Python Flask app.

Projects
Course Planner
- Built a course planner with Python and SQL.

Education
B.S. Computer Science, University of Texas, 2025
"""

EXPERIENCED = """Alex Rivera
alex.rivera@example.com | 206-555-0144 | Seattle, WA
https://github.com/alexrivera

Professional Summary
Backend engineer who builds APIs and data services.

Skills
Python, FastAPI, PostgreSQL, Docker, AWS, Redis

Experience
Senior Software Engineer at Northwind
Jan 2021 - Present
- Developed FastAPI services for order processing.
- Implemented PostgreSQL queries for reporting.
- Maintained Docker deployments on AWS.

Software Engineer at Contoso
Jun 2018 - Dec 2020
- Built internal REST APIs in Python.

Education
B.S. Software Engineering, University of Washington, 2018
"""

NON_TECH = """Jordan Lee
jordan.lee@example.com | 312-555-0100 | Chicago, IL

Professional Summary
Operations coordinator supporting scheduling and vendor communication.

Skills
Scheduling, Excel, Communication, Vendor management

Experience
Operations Coordinator at Lakeside Clinic
Mar 2020 - Present
- Coordinated patient scheduling across three departments.
- Responsible for weekly vendor check-ins.

Education
B.A. Communications, DePaul University, 2019
"""

CAREER_SWITCHER = """Sam Patel
sam.patel@example.com

Professional Summary
Teacher moving into instructional design.

Skills
Curriculum design, Communication, Google Workspace

Experience
High School Teacher at Lincoln High
Aug 2016 - Jun 2025
- Designed lesson plans for 120 students.
- Helped with after-school tutoring.

Education
B.A. English, 2016
"""

JD_BACKEND = """Senior Backend Engineer
We are hiring a Senior Backend Engineer.
Required: Python, FastAPI, PostgreSQL, Docker, AWS.
Preferred: Redis, Kubernetes.
Responsibilities:
- Design and maintain backend APIs
- Improve database performance
- Collaborate with product teams
Bachelor's degree preferred.
5+ years of experience.
"""

JD_JUNIOR = """Junior Software Engineer
Required: Python, SQL, Git.
Preferred: Flask.
"""


def make_pdf(text: str, pages: int = 1) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for index in range(pages):
        y = 750
        pdf.drawString(72, y, f"Page {index + 1}")
        y -= 20
        for line in text.splitlines():
            pdf.drawString(72, y, line[:90])
            y -= 14
            if y < 72:
                pdf.showPage()
                y = 750
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_docx(text: str) -> bytes:
    document = Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_scanned_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    live = request.node.get_closest_marker("live") is not None
    if not live or os.getenv("RUN_LIVE_TESTS") != "1":
        monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
    get_settings.cache_clear()
    from app.providers.gemini import reset_provider
    from app.providers.status import reset_ai_status

    reset_provider()
    reset_ai_status()
    limiter.reset()
    jobs.reset()
    yield
    get_settings.cache_clear()
    limiter.reset()
    jobs.reset()


@pytest.fixture
def client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(create_app())
