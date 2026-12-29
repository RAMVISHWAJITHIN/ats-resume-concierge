import pytest
from tests.conftest import CAREER_SWITCHER, EXPERIENCED, FRESH_GRAD, JD_BACKEND, JD_JUNIOR, NON_TECH

from app.parsing.resume_parser import parse_resume_text
from app.pipeline.orchestrator import optimize_resume


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "resume_text,jd",
    [
        (FRESH_GRAD, JD_JUNIOR),
        (EXPERIENCED, JD_BACKEND),
        (NON_TECH, "Operations Manager. Required: scheduling, Excel, communication."),
        (CAREER_SWITCHER, "Instructional Designer. Required: curriculum design, communication."),
    ],
)
async def test_optimize_personas_without_llm(resume_text: str, jd: str) -> None:
    resume = parse_resume_text(resume_text)
    result = await optimize_resume(resume=resume, jd_text=jd, provider=None)
    assert result["optimized"]["markdown"]
    assert 0 <= result["optimized"]["score"]["total"] <= 100
    assert result["llm_used"] is False
    assert "40%" not in result["optimized"]["markdown"]
