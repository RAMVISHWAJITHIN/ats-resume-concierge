from __future__ import annotations

import io

import pytest
from pypdf import PdfReader

from app.generation.documents import fit_resume
from app.parsing.resume_parser import parse_resume_text
from app.pipeline.orchestrator import optimize_resume
from app.schemas import ResumeDocument
from app.scoring.ats import score_document
from app.security.pii import PHONE_RE, strip_contact_for_model

RESUME = """Asha Example
Hyderabad, TS | 98765 43210 | asha.example@example.com

Summary
Full-stack developer who builds web apps.

Key Strengths
Communicates clearly with project teammates.

Technical Skills
Programming Languages: Java, Python

Projects
Campus Cart
- Built a cart app with React and Node.js.

Education
JNTUH University College of Engineering Jagtial
Bachelor of Technology - 7.4 CGPA
Dec 2021 - Jul 2025
Alphores Junior College
Intermediate - 96.2%
May 2019 - Mar 2021
Vivekananda High School
High School - 10 CGPA
Jun 2018 - Apr 2019
"""

JD = "Required: communication, React, 1+ years of experience."


def test_education_pairs_each_degree_with_nearest_institution() -> None:
    resume = parse_resume_text(RESUME)
    by_degree = {item.credential: item for item in resume.education}
    btech = next(item for item in resume.education if item.credential.startswith("Bachelor"))
    intermediate = next(item for item in resume.education if item.credential.startswith("Intermediate"))
    high_school = next(item for item in resume.education if item.credential.startswith("High School"))
    assert "JNTUH" in btech.school
    assert "Alphores" in intermediate.school
    assert "Vivekananda" in high_school.school
    assert btech.dates and "2021" in btech.dates and "2025" in btech.dates
    assert "7.4" in btech.details
    assert "96.2" in intermediate.details
    assert "10" in high_school.details
    assert resume.education[0].credential.startswith("Bachelor")
    assert "Alphores" not in btech.school
    assert by_degree


def test_indian_phones_are_extracted_and_redacted() -> None:
    for phone in ("98765 43210", "98765-43210", "+91 98765 43210", "+91-98765-43210", "098765 43210"):
        assert PHONE_RE.search(phone)
        resume = parse_resume_text(f"Asha Example\n{phone}\nasha.example@example.com\n")
        assert resume.contact.phone
        assert "98765" in resume.contact.phone
        redacted = strip_contact_for_model(f"Call {phone} today")
        assert "98765" not in redacted
        rendered = fit_resume(resume, "professional_classic")
        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(rendered["pdf"])).pages)
        assert "98765" in text


def test_communication_variant_matches_without_inventing_years() -> None:
    resume = parse_resume_text(RESUME)
    score = score_document(resume, JD)
    assert "communication" not in score.missing_required
    assert any("1+ years" in item for item in score.missing_required)


@pytest.mark.asyncio
async def test_mocked_gemini_rewrite_is_kept_and_scored() -> None:
    resume = parse_resume_text(RESUME)

    class Provider:
        name = "gemini"
        model = "mock"
        used_fallback = False
        last_notice = None

        async def generate_json(self, **kwargs):  # type: ignore[no-untyped-def]
            return {
                "summary": "Full-stack developer who builds React and Node.js web apps and communicates clearly with project teammates.",
                "technical_skills": resume.technical_skills,
                "projects": [{"bullets": ["Built a React and Node.js cart app."]}],
            }

    result = await optimize_resume(resume=resume, jd_text=JD, provider=Provider())
    optimized = result["optimized"]
    assert result["llm_used"] is True
    assert optimized["resume"]["summary"] != resume.summary
    assert "communicates clearly" in optimized["resume"]["summary"].lower()
    assert optimized["resume"]["projects"][0]["bullets"] == ["Built a React and Node.js cart app."]
    assert optimized["changes"]
    assert optimized["markdown"] != result["original"]["markdown"]
    optimized_resume = ResumeDocument.model_validate(optimized["resume"])
    assert optimized["score"]["total"] == score_document(optimized_resume, JD).total
    assert "1+ years" in " ".join(optimized["score"]["missing_required"])
    assert "98765" not in optimized["markdown"] or resume.contact.phone
