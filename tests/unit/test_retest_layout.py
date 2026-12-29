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


def test_pdf_drops_unused_helvetica() -> None:
    pdf = generate_pdf(SAMPLE_RESUME)
    reader = PdfReader(BytesIO(pdf))
    fonts = []
    for page in reader.pages:
        for font in page["/Resources"]["/Font"].values():
            fonts.append(str(font.get("/BaseFont")))
    assert all("Helvetica" not in name for name in fonts)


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
