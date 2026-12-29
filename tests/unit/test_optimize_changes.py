from __future__ import annotations

import pytest

from app.parsing.resume_parser import parse_resume_text
from app.pipeline.orchestrator import optimize_resume
from app.pipeline.tailor import (
    apply_model_tailor,
    changes_are_equivalent,
    deterministic_tailor,
    diff_documents,
    merge_truncated_bullets,
)
from app.schemas import JobDescription, ProjectItem

WRAPPED = """Asha Mehta
asha.mehta@example.com

Projects
Campus Cart | React
- Wrote unit tests ensuring reliability and achieving
95% coverage during the demo week.
- Cut page load time by 30%
"""


def test_identical_and_punctuation_only_changes_are_ignored() -> None:
    assert changes_are_equivalent("Cut load time by 30%", "Cut load time by 30%.")
    assert changes_are_equivalent("• Built the planner.", "Built the planner")
    original = parse_resume_text("Sam\n\nProjects\nPlanner\n- Built the planner in Python.\n")
    revised = original.model_copy(deep=True)
    revised.projects[0].bullets = ["Built the planner in Python"]
    assert diff_documents(original, revised) == []

    same = original.model_copy(deep=True)
    same.projects = [ProjectItem(name="Planner", bullets=["Built the planner in Python."])]
    assert diff_documents(original, same) == []


def test_truncated_fragment_is_merged_not_punctuated() -> None:
    merged = merge_truncated_bullets(
        [
            "Wrote unit tests ensuring reliability and achieving",
            "95% coverage during the demo week.",
        ]
    )
    assert merged == ["Wrote unit tests ensuring reliability and achieving 95% coverage during the demo week."]

    resume = parse_resume_text(WRAPPED)
    tailored = deterministic_tailor(resume, JobDescription(raw_text="Required: React."))
    bullets = " ".join(tailored.document.projects[0].bullets)
    assert "achieving 95% coverage" in bullets
    assert "achieving." not in bullets
    assert all("achieving." != change.revised for change in tailored.changes)


@pytest.mark.asyncio
async def test_optimize_merges_wrapped_project_tail_and_reports_empty_changes() -> None:
    resume = parse_resume_text(
        "Sam Lee\nsam.lee@example.com\n\nProjects\nPlanner\n- Built the planner in Python.\n"
    )
    result = await optimize_resume(
        resume=resume,
        jd_text="Junior developer. Required: Python.",
        provider=None,
    )
    assert result["optimized"]["changes"] == []
    assert result["optimized"]["changes_message"] == (
        "AI rewriting was unavailable, so the deterministic path ran. "
        "No wording changes were needed. Your bullets already match the job description."
    )
    assert result["llm_used"] is False
    assert result["llm_notice"]


def test_grounded_model_rewrite_is_kept() -> None:
    resume = parse_resume_text(
        "Sam Lee\n\nExperience\nIntern at Acme\n2024 - 2025\n- Built internal dashboards for student services.\n"
    )
    tailored = apply_model_tailor(
        resume,
        {"experience": [{"bullets": ["Developed internal dashboards for student services."]}]},
    )
    assert tailored.document.experience[0].bullets == ["Developed internal dashboards for student services."]
    assert any("Developed internal dashboards" in change.revised for change in tailored.changes)


def test_unsupported_model_rewrite_does_not_replace_the_source_bullet() -> None:
    resume = parse_resume_text(
        "Sam Lee\n\nExperience\nIntern at Acme\n2024 - 2025\n- Built internal dashboards for student services.\n"
    )
    tailored = apply_model_tailor(
        resume,
        {"experience": [{"bullets": ["Built internal dashboards and increased revenue by 40%."]}]},
    )
    assert tailored.document.experience[0].bullets == ["Built internal dashboards for student services."]
    assert all("40%" not in change.revised for change in tailored.changes)
