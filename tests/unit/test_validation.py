from tests.conftest import FRESH_GRAD, JD_JUNIOR

from app.analysis.jd_analyzer import analyze_job_description
from app.parsing.resume_parser import parse_resume_text
from app.pipeline.tailor import deterministic_tailor
from app.validation.claims import validate_claims


def test_fabricated_metric_is_blocked() -> None:
    resume = parse_resume_text(FRESH_GRAD)
    issues = validate_claims(resume, "Reduced application latency by 40% using React.")
    assert any(issue.severity == "block" for issue in issues)


def test_deterministic_tailor_does_not_invent_metrics() -> None:
    resume = parse_resume_text(FRESH_GRAD)
    tailored = deterministic_tailor(resume, analyze_job_description(JD_JUNIOR))
    assert "40%" not in tailored.markdown
    assert "Developed" in tailored.markdown or "Supported" in tailored.markdown
    blocking = [issue for issue in tailored.validation_issues if issue.severity == "block"]
    assert blocking == []


def test_vague_wording_detected_in_fresh_grad() -> None:
    resume = parse_resume_text(FRESH_GRAD)
    tailored = deterministic_tailor(resume, analyze_job_description(JD_JUNIOR))
    originals = " ".join(change.original.lower() for change in tailored.changes)
    assert "worked on" in originals or "helped with" in originals
