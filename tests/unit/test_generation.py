from tests.conftest import EXPERIENCED

from app.generation.documents import generate_docx, generate_pdf, validate_docx, validate_pdf
from app.generation.templates import list_templates
from app.parsing.resume_parser import parse_resume_text


def test_all_templates_listed() -> None:
    names = {item["id"] for item in list_templates()}
    assert names == {
        "professional_classic",
        "modern_minimal",
        "technical_developer",
        "fresh_graduate",
        "experienced_professional",
        "executive",
        "academic",
    }


def test_pdf_and_docx_generation() -> None:
    resume = parse_resume_text(EXPERIENCED)
    pdf = generate_pdf(resume, "modern_minimal")
    docx = generate_docx(resume, "technical_developer")
    validate_pdf(pdf, resume)
    validate_docx(docx, resume)
    assert pdf.startswith(b"%PDF")
    assert docx[:2] == b"PK"
    from io import BytesIO

    from pypdf import PdfReader

    extracted = "\n".join((page.extract_text() or "") for page in PdfReader(BytesIO(pdf)).pages)
    assert extracted.count("alex.rivera@example.com") == 1
