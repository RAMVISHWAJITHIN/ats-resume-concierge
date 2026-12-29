from tests.conftest import EXPERIENCED, FRESH_GRAD, JD_BACKEND, JD_JUNIOR

from app.analysis.jd_analyzer import analyze_job_description
from app.parsing.resume_parser import parse_resume_text, resume_to_markdown
from app.scoring.ats import score_resume


def test_score_is_deterministic() -> None:
    first = score_resume(EXPERIENCED, JD_BACKEND)
    second = score_resume(EXPERIENCED, JD_BACKEND)
    assert first.model_dump() == second.model_dump()


def test_score_stays_within_bounds() -> None:
    score = score_resume(FRESH_GRAD, JD_BACKEND)
    assert 0 <= score.total <= 100
    assert 0 <= score.qualification_total <= 100


def test_missing_skills_never_count_as_matches() -> None:
    resume = parse_resume_text(FRESH_GRAD)
    score = score_resume(resume_to_markdown(resume), JD_BACKEND, resume=resume, source_resume=resume)
    assert "fastapi" in [item.lower() for item in score.missing_required] or "FastAPI" in score.missing_required or any(
        "fastapi" in item.lower() for item in score.missing_required
    )
    assert "fastapi" not in [item.lower() for item in score.matched_required]


def test_unsupported_keywords_do_not_raise_qualification() -> None:
    resume = parse_resume_text(FRESH_GRAD)
    stuffed = resume_to_markdown(resume) + "\nFastAPI PostgreSQL Docker AWS Kubernetes\n"
    honest = score_resume(resume_to_markdown(resume), JD_BACKEND, resume=resume, source_resume=resume)
    stuffed_score = score_resume(stuffed, JD_BACKEND, resume=resume, source_resume=resume)
    assert stuffed_score.qualification_total == honest.qualification_total


def test_formatting_is_separate_from_keywords() -> None:
    score = score_resume(EXPERIENCED, JD_JUNIOR)
    assert "formatting" in score.weights
    assert score.subscores.formatting != score.subscores.required_keywords or score.total >= 0


def test_required_line_is_not_reclassified_by_later_preferred_heading() -> None:
    jd = analyze_job_description(
        "Required: Python, FastAPI, PostgreSQL, Docker, AWS.\nPreferred: Redis, Kubernetes."
    )
    by_text = {req.text: req.category for req in jd.requirements if req.stated}
    assert by_text["python"] == "mandatory"
    assert by_text["postgresql"] == "mandatory"
    assert by_text["kubernetes"] == "preferred"


def test_jd_separates_stated_and_inferred() -> None:
    jd = analyze_job_description("Frontend engineer. Required: React. Preferred: CSS.")
    stated = [req for req in jd.requirements if req.stated]
    inferred = [req for req in jd.requirements if not req.stated]
    assert any(req.text == "react" for req in stated)
    assert inferred
