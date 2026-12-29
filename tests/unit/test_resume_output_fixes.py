from __future__ import annotations

import io
import zlib

from docx import Document
from pypdf import PdfReader

from app.generation.documents import fit_resume
from app.generation.templates import TEMPLATES
from app.parsing.resume_parser import parse_resume_text

WRAPPED_RESUME = """Asha Mehta
Hyderabad, TS | 90000 11111 | asha.mehta@example.com | linkedin.com/in/ashamehta
GitHub Profile Summary
Full-stack developer who builds web apps with React and Node.js.

Technical Skills
Programming Languages: Java, Python, JavaScript (ES6+),
TypeScript.
Front-End: HTML5,
CSS3, Tailwind CSS, Bootstrap, React.js.
Back-End: Node.js, Express.js.
Database: MongoDB, MySQL.
Tools & Platforms: Git, GitHub.

Projects
Quick Blogger | MERN Stack, React, Node.js
• Built a blogging app that handled 20+ monthly
orders.
• Cut page load times by
25%.
Campus Cart | React, Express
• Wrote unit tests with 95% coverage. Achieved 99.9% uptime
during the demo week.

Certifications
• •The Complete Full-Stack Web Development Bootcamp.
• •SQL certifications from a university program.
• Key Strengths
• Communicates clearly with project teammates.
• Accepts responsibility for assigned work.
• Adapts quickly to new tools.

Education
High School
Board of Secondary Education - 10 CGPA.
2018 - 2020
Intermediate
Board of Intermediate Education - 92%.
2020 - 2022
B.Tech in Computer Science
Example Institute of Technology - 8.2 CGPA.
2022 - 2026
"""


def _pdf_text(pdf: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _docx_text(docx: bytes) -> str:
    document = Document(io.BytesIO(docx))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def _pdf_has_black_headings(pdf: bytes) -> bool:
    reader = PdfReader(io.BytesIO(pdf))
    content = reader.pages[0].get_contents().get_data()
    if content.startswith(b"x"):
        try:
            content = zlib.decompress(content)
        except zlib.error:
            pass
    text = content.decode("latin-1", errors="ignore")
    navy = ("0.117647", "0.227451", "0.058824", "0.372549")
    black = "0.066667" in text or "0.066666" in text or ".06666" in text
    return black and not any(token in text for token in navy)


def test_wrapped_resume_keeps_structure() -> None:
    resume = parse_resume_text(WRAPPED_RESUME)
    skills = " | ".join(resume.technical_skills)
    assert "Programming Languages: Java, Python, JavaScript (ES6+), TypeScript" in skills
    assert "Front-End: HTML5, CSS3, Tailwind CSS, Bootstrap, React.js" in skills
    assert "Back-End: Node.js, Express.js" in skills
    assert "Database: MongoDB, MySQL" in skills
    assert "Tools & Platforms: Git, GitHub" in skills
    assert ".," not in skills
    assert not any(skill.startswith("Python,") or skill == "Python" for skill in resume.technical_skills)

    assert "asha.mehta@example.com" not in resume.summary.lower()
    assert "90000" not in resume.summary
    assert "linkedin" not in resume.summary.lower()
    assert "github profile" not in resume.summary.lower()
    assert "Hyderabad" not in resume.summary
    assert "Full-stack developer" in resume.summary

    strengths = resume.other_sections.get("key_strengths", "")
    assert "Communicates clearly" in strengths
    assert "Accepts responsibility" in strengths
    assert "Adapts quickly" in strengths
    assert all("Key Strengths" not in item for item in resume.certifications)
    assert all(not item.startswith("•") for item in resume.certifications)
    assert any("Full-Stack" in item for item in resume.certifications)
    assert any("SQL certifications" in item for item in resume.certifications)

    assert [project.name for project in resume.projects] == [
        "Quick Blogger | MERN Stack, React, Node.js",
        "Campus Cart | React, Express",
    ]
    blogger = " ".join(resume.projects[0].bullets)
    cart = " ".join(resume.projects[1].bullets)
    assert "20+ monthly orders." in blogger
    assert "load times by 25%." in blogger
    assert "95% coverage. Achieved 99.9% uptime during the demo week." in cart
    assert "orders." not in resume.projects[0].name

    credentials = [item.credential for item in resume.education]
    assert credentials[0].startswith("B.Tech")
    assert any(item.startswith("Intermediate") for item in credentials)
    assert any(item.startswith("High School") for item in credentials)
    btech = resume.education[0]
    assert "Example Institute of Technology" in btech.school
    assert "8.2" in f"{btech.school} {btech.details}"
    assert btech.dates
    high_school = next(item for item in resume.education if item.credential.startswith("High School"))
    assert "Board of Secondary Education" in high_school.school
    assert "10" in f"{high_school.school} {high_school.details}"


def test_rendered_resume_order_and_black_headings() -> None:
    resume = parse_resume_text(WRAPPED_RESUME)
    for template_id, template in TEMPLATES.items():
        assert template["accent"].lower() == "#111111"
        rendered = fit_resume(resume, template_id)
        pdf_text = _pdf_text(rendered["pdf"])
        docx_text = _docx_text(rendered["docx"])
        for text in (pdf_text, docx_text):
            assert "Java, Python, JavaScript (ES6+), TypeScript" in text
            assert "HTML5, CSS3, Tailwind CSS, Bootstrap, React.js" in text
            assert "20+ monthly orders." in text
            assert "25%." in text
            assert "99.9% uptime during the demo week." in text
            assert "• •" not in text
            assert "Key Strengths" in text or "KEY STRENGTHS" in text
            assert text.index("B.Tech") < text.index("Intermediate") < text.index("High School")
            summary_at = text.lower().index("full-stack developer")
            skills_at = text.lower().index("programming languages")
            assert summary_at < skills_at
            assert "asha.mehta@example.com" in text
            assert text.lower().count("github profile summary") == 0
        assert "Quick Blogger" in pdf_text
        assert _pdf_has_black_headings(rendered["pdf"])
        document = Document(io.BytesIO(rendered["docx"]))
        heading_colors = []
        for paragraph in document.paragraphs:
            if paragraph.text.strip() in {"TECHNICAL SKILLS", "Technical Skills", "KEY STRENGTHS", "Key Strengths"}:
                heading_colors.extend(str(run.font.color.rgb) for run in paragraph.runs if run.font.color.rgb)
        assert heading_colors
        assert all(color == "111111" for color in heading_colors)
