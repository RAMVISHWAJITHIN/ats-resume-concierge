from __future__ import annotations

import pytest
from tests.conftest import EXPERIENCED, FRESH_GRAD, make_docx, make_pdf, make_scanned_pdf

from app.parsing.extract import extract_docx, extract_pdf, extract_txt
from app.parsing.resume_parser import parse_resume_text
from app.security.uploads import UploadError, validate_upload


def test_parse_txt_resume_extracts_sections() -> None:
    resume = parse_resume_text(FRESH_GRAD)
    assert resume.contact.email == "priya.shah@example.com"
    assert resume.experience
    assert "Python" in resume.technical_skills
    assert resume.education


def test_parse_experienced_resume() -> None:
    resume = parse_resume_text(EXPERIENCED)
    assert resume.contact.name == "Alex Rivera"
    assert any("FastAPI" in skill for skill in resume.technical_skills)
    assert resume.experience[0].start


def test_pdf_extraction_and_multipage() -> None:
    pdf = make_pdf(EXPERIENCED, pages=2)
    extracted = extract_pdf(pdf)
    assert "Alex Rivera" in extracted.text
    assert extracted.page_count >= 2


def test_docx_extraction() -> None:
    extracted = extract_docx(make_docx(FRESH_GRAD))
    assert "Priya Shah" in extracted.text


def test_txt_unicode() -> None:
    extracted = extract_txt("José Álvarez\nIngeniero de software\n".encode())
    assert "José" in extracted.text


def test_empty_txt_rejected() -> None:
    with pytest.raises(UploadError):
        extract_txt(b"   ")


def test_malformed_pdf_rejected() -> None:
    with pytest.raises(UploadError):
        validate_upload("resume.pdf", b"%PDF-not-really", "application/pdf")
        extract_pdf(b"%PDF-not-really")


def test_scanned_pdf_detected_honestly() -> None:
    with pytest.raises(UploadError) as exc:
        extract_pdf(make_scanned_pdf())
    message = str(exc.value).lower()
    assert "text" in message or "ocr" in message or "paste" in message


def test_duplicate_sections_are_reported() -> None:
    text = FRESH_GRAD + "\nSkills\nDocker\n"
    resume = parse_resume_text(text)
    assert "skills" in resume.duplicate_sections
    assert resume.warnings
