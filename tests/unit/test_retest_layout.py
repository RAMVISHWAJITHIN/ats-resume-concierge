from io import BytesIO

from docx import Document
from pypdf import PdfReader

from app.generation.cover import build_cover_plan
from app.generation.documents import generate_docx, generate_pdf
from app.generation.sample import SAMPLE_RESUME
from app.schemas import ProjectItem


def test_cover_letter_strips_duplicate_greeting_and_splits_body() -> None:
    plan = build_cover_plan(
        text=(
            "Dear Priya Nair,\n"
            "Dear Hiring Manager, I am applying for the engineer role. "
            "My background includes Python and FastAPI services. "
            "I have built reporting tools listed on my resume. "
            "I would welcome a conversation about the role. "
            "Thank you for your consideration.\n"
            "Sincerely,\nJordan Hale"
        ),
        resume=SAMPLE_RESUME,
        recipient_name="Priya Nair",
    )
    texts = ["".join(run.text for run in block.runs) for block in plan.blocks]
    greetings = [text for text in texts if text.lower().startswith("dear ")]
    assert greetings == ["Dear Priya Nair,"]
    body = [block for block in plan.blocks if block.kind == "cover_body"]
    assert 1 <= len(body) <= 5
    assert all("Dear Hiring Manager" not in "".join(run.text for run in block.runs) for block in body)


def test_docx_bolds_only_skill_and_subject_labels() -> None:
    data = generate_docx(SAMPLE_RESUME)
    document = Document(BytesIO(data))
    soft = next(p for p in document.paragraphs if "Soft Skills" in p.text)
    bold_bits = [run.text for run in soft.runs if run.bold]
    regular_bits = [run.text for run in soft.runs if not run.bold]
    assert any("Soft Skills" in bit for bit in bold_bits)
    assert any("Communication" in bit for bit in regular_bits)


def test_generated_pdfs_have_extractable_text() -> None:
    from app.generation.documents import generate_cover_letter_pdf
    from app.generation.templates import list_templates

    for item in list_templates():
        pdf = generate_pdf(SAMPLE_RESUME, item["id"])
        reader = PdfReader(BytesIO(pdf))
        assert len(reader.pages) >= 1
        contents = reader.pages[0].get_contents()
        assert contents is not None and hasattr(contents, "get_data")
        assert contents.get_data()
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        assert "Jordan Hale" in text
        assert "Northwind Analytics" in text
    cover = generate_cover_letter_pdf(
        "I am applying for the Software Engineer role.\n\nThank you for your consideration.",
        resume=SAMPLE_RESUME,
    )
    cover_text = "\n".join((page.extract_text() or "") for page in PdfReader(BytesIO(cover)).pages)
    assert "Jordan Hale" in cover_text
    assert "Dear Hiring Manager" in cover_text
    assert "Thank you for your consideration." in cover_text


def test_cover_signoff_strips_only_whole_closing_lines() -> None:
    from app.generation.cover import parse_legacy_letter, split_body_paragraphs
    from app.generation.documents import generate_cover_letter_docx, generate_cover_letter_pdf
    from app.schemas import ContactInfo

    kept = split_body_paragraphs(["Thank you for your consideration."], "Jordan Hale")
    assert kept == ["Thank you for your consideration."]
    assert split_body_paragraphs(["Thank you,\nJordan Hale"], "Jordan Hale") == []
    assert split_body_paragraphs(["Sincerely,"], "Jordan Hale") == []

    parsed = parse_legacy_letter(
        "Thank you for your consideration.\n\nThank you,\nJordan Hale\n\nSincerely,",
        ContactInfo(name="Jordan Hale"),
    )
    paragraphs = parsed["paragraphs"]
    assert paragraphs == ["Thank you for your consideration."]

    letter = "I am applying for the Software Engineer role.\n\nThank you for your consideration.\n\nThank you,\nJordan Hale\n\nSincerely,"
    pdf_bytes = generate_cover_letter_pdf(letter, resume=SAMPLE_RESUME)
    pdf_text = "\n".join((page.extract_text() or "") for page in PdfReader(BytesIO(pdf_bytes)).pages)
    docx = Document(BytesIO(generate_cover_letter_docx(letter, resume=SAMPLE_RESUME)))
    docx_text = "\n".join(p.text for p in docx.paragraphs)
    assert "Thank you for your consideration." in pdf_text
    assert "Thank you for your consideration." in docx_text
    assert "for your consideration." not in pdf_text.replace("Thank you for your consideration.", "")


def test_project_description_is_not_repeated_as_bullet() -> None:
    resume = SAMPLE_RESUME.model_copy(deep=True)
    resume.projects = [
        ProjectItem(
            name="Course Planner",
            description="Built a course planner with Python and SQL.",
            bullets=["Built a course planner with Python and SQL."],
        )
    ]
    pdf = generate_pdf(resume)
    text = "\n".join((page.extract_text() or "") for page in PdfReader(BytesIO(pdf)).pages)
    assert text.count("Built a course planner with Python and SQL.") == 1
