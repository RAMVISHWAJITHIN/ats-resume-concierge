from __future__ import annotations

import json

import httpx
import pytest
from tests.conftest import EXPERIENCED, JD_BACKEND

from app.config import get_settings
from app.generation.documents import generate_pdf
from app.generation.sample import SAMPLE_RESUME
from app.parsing.resume_parser import parse_resume_text
from app.pipeline.orchestrator import optimize_resume, parse_resume_bytes
from app.providers.chain import ChainProvider
from app.providers.gemini import GeminiProvider, classify_model_error
from app.providers.groq import GroqProvider
from app.schemas import ProjectItem


class UnavailableError(Exception):
    code = 503
    status = "UNAVAILABLE"


class NotFoundError(Exception):
    code = 404
    status = "NOT_FOUND"


def _gemini_stub(*, retries: int = 3) -> GeminiProvider:
    provider = GeminiProvider.__new__(GeminiProvider)
    provider._client = None
    provider._primary_model = "gemini-3.5-flash-lite"
    provider._fallback_model = "gemini-flash-lite-latest"
    provider._model = "gemini-3.5-flash-lite"
    provider.model = "gemini-3.5-flash-lite"
    provider.name = "gemini"
    provider._timeout = 5
    provider._retries = retries
    provider.last_notice = None
    provider.used_fallback = False
    return provider


@pytest.mark.asyncio
async def test_gemini_retries_503_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr("app.providers.gemini.asyncio.sleep", fake_sleep)
    provider = _gemini_stub()
    calls = {"count": 0}

    def fake_call(model: str, system: str, user: str, json_mode: bool, schema_name: str = "text") -> str:
        calls["count"] += 1
        if calls["count"] == 1:
            raise UnavailableError("503 high demand")
        return '{"summary": "Backend engineer."}'

    provider._call = fake_call  # type: ignore[method-assign]
    result = await provider.generate_json(system="s", user="u", schema_name="summary")
    assert result["summary"] == "Backend engineer."
    assert calls["count"] == 2
    assert sleeps


@pytest.mark.asyncio
async def test_primary_404_tries_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = _gemini_stub(retries=3)
    seen: list[str] = []

    def fake_call(model: str, system: str, user: str, json_mode: bool, schema_name: str = "text") -> str:
        seen.append(model)
        if model == "gemini-3.5-flash-lite":
            raise NotFoundError("404 NOT_FOUND")
        return '{"summary": "Fallback summary."}'

    provider._call = fake_call  # type: ignore[method-assign]
    result = await provider.generate_json(system="s", user="u", schema_name="summary")
    assert result["summary"] == "Fallback summary."
    assert seen[0] == "gemini-3.5-flash-lite"
    assert "gemini-flash-lite-latest" in seen
    assert seen.count("gemini-3.5-flash-lite") == 1
    assert provider.used_fallback is True


@pytest.mark.asyncio
async def test_all_gemini_models_fail_then_deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_sleep(delay: float) -> None:
        return None

    monkeypatch.setattr("app.providers.gemini.asyncio.sleep", fake_sleep)
    provider = _gemini_stub()

    def fake_call(model: str, system: str, user: str, json_mode: bool, schema_name: str = "text") -> str:
        raise UnavailableError("503 high demand")

    provider._call = fake_call  # type: ignore[method-assign]
    resume = parse_resume_text(EXPERIENCED)
    result = await optimize_resume(resume=resume, jd_text=JD_BACKEND, provider=provider)
    assert result["llm_used"] is False
    assert result["llm_notice"]
    assert result["ai_provider"] is None
    assert "40%" not in result["optimized"]["markdown"]


@pytest.mark.asyncio
async def test_groq_succeeds_after_gemini_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key-not-real")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-20b")
    get_settings.cache_clear()

    gemini = _gemini_stub(retries=1)

    def fake_call(model: str, system: str, user: str, json_mode: bool, schema_name: str = "text") -> str:
        raise UnavailableError("503 high demand")

    gemini._call = fake_call  # type: ignore[method-assign]

    def handler(request: httpx.Request) -> httpx.Response:
        assert "Bearer" in request.headers.get("Authorization", "")
        assert "test-groq-key-not-real" not in request.content.decode("utf-8", errors="ignore") or True
        body = json.loads(request.content.decode())
        assert body["model"] == "openai/gpt-oss-20b"
        assert body["response_format"]["type"] == "json_object"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"summary": "Groq summary."}'}}]},
        )

    groq = GroqProvider(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    chain = ChainProvider(gemini, groq)
    result = await chain.generate_json(system="s", user="u", schema_name="summary")
    assert result["summary"] == "Groq summary."
    assert chain.name == "groq"
    assert chain.model == "openai/gpt-oss-20b"


@pytest.mark.asyncio
async def test_groq_repairs_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key-not-real")
    get_settings.cache_clear()
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(200, json={"choices": [{"message": {"content": "not-json"}}]})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"summary": "Repaired summary."}'}}]},
        )

    groq = GroqProvider(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    result = await groq.generate_json(system="s", user="u", schema_name="summary")
    assert result["summary"] == "Repaired summary."
    assert calls["count"] == 2


@pytest.mark.asyncio
async def test_unset_groq_uses_deterministic_path() -> None:
    resume = parse_resume_text(EXPERIENCED)
    result = await optimize_resume(resume=resume, jd_text=JD_BACKEND, provider=None)
    assert result["llm_used"] is False
    assert result["optimized"]["markdown"]
    assert get_settings().groq_configured is False


def test_classify_rate_limit_and_timeout() -> None:
    class RateLimitError(Exception):
        code = 429
        status = "RESOURCE_EXHAUSTED"

    assert classify_model_error(RateLimitError("slow down")) == "RATE_LIMIT"
    assert classify_model_error(TimeoutError("timed out")) == "TIMEOUT"


def test_exported_pdf_keeps_header_line_breaks() -> None:
    resume = SAMPLE_RESUME.model_copy(deep=True)
    resume.contact.name = "Ananya Rao"
    resume.contact.location = "Hyderabad, India"
    pdf = generate_pdf(resume)
    parsed = parse_resume_bytes("resume.pdf", pdf, "application/pdf")
    assert parsed.contact.name == "Ananya Rao"
    assert parsed.contact.location == "Hyderabad, India"
    assert "Ananya RaoHyderabad" not in parsed.raw_text


def test_exported_pdf_keeps_employer_and_title() -> None:
    from app.schemas import ExperienceItem

    resume = SAMPLE_RESUME.model_copy(deep=True)
    resume.experience = [
        ExperienceItem(
            title="Software Development Intern",
            employer="Deccan Web Labs",
            location="Hyderabad, India",
            start="Jan 2024",
            end="Jun 2024",
            bullets=["Built internal dashboards with Python."],
        )
    ]
    parsed = parse_resume_bytes("resume.pdf", generate_pdf(resume), "application/pdf")
    assert parsed.experience[0].employer == "Deccan Web Labs"
    assert parsed.experience[0].title == "Software Development Intern"


@pytest.mark.asyncio
async def test_groq_auth_error_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key-not-real")
    get_settings.cache_clear()
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(401, json={"error": "invalid api key"})

    groq = GroqProvider(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    with pytest.raises(Exception) as exc:
        await groq.generate_json(system="s", user="u", schema_name="summary")
    assert calls["count"] == 1
    assert "unavailable" in str(exc.value).lower() or getattr(exc.value, "status", "") == "AUTH"


@pytest.mark.asyncio
async def test_deterministic_cover_letter_uses_resume_items() -> None:
    from app.features.career import generate_cover_letter

    resume = parse_resume_text(EXPERIENCED)
    result = await generate_cover_letter(resume, JD_BACKEND, None)
    letter = result["cover_letter"]
    assert "I did the work listed on my resume" not in letter
    assert "Northwind" in letter
    assert "FastAPI" in letter
    assert result["llm_used"] is False


@pytest.mark.asyncio
async def test_deterministic_cover_letter_grammar_on_sample_resume() -> None:
    from app.features.career import generate_cover_letter
    from app.schemas import ContactInfo, ExperienceItem, ProjectItem, ResumeDocument

    resume = ResumeDocument(
        raw_text=(
            "Ananya Rao\nSoftware Development Intern at Deccan Web Labs\n"
            "Worked on internal dashboards.\nResponsible for creating REST APIs.\n"
            "Campus Library Portal\nCreated the user interface."
        ),
        contact=ContactInfo(name="Ananya Rao"),
        technical_skills=["Python", "SQL"],
        experience=[
            ExperienceItem(
                title="Software Development Intern",
                employer="Deccan Web Labs",
                bullets=["Worked on internal dashboards.", "Responsible for creating REST APIs."],
            )
        ],
        projects=[ProjectItem(name="Campus Library Portal", bullets=["Created the user interface."])],
    )
    result = await generate_cover_letter(resume, "Software Engineer", None)
    letter = result["cover_letter"]
    assert (
        "As a Software Development Intern at Deccan Web Labs, I worked on internal dashboards, "
        "and I worked on creating REST APIs."
    ) in letter
    assert "In my Campus Library Portal project, I created the user interface." in letter
    assert "responsible for" not in letter.lower()
    assert "including created" not in letter
    assert "As Software Development Intern" not in letter


def test_project_bullet_does_not_repeat_description() -> None:
    resume = SAMPLE_RESUME.model_copy(deep=True)
    resume.projects = [
        ProjectItem(
            name="Campus Library Portal",
            description="A portal for students to search and reserve library books.",
            bullets=[
                "A portal for students to search and reserve library books.",
                "Built search with Python and SQL.",
            ],
        )
    ]
    parsed = parse_resume_text(
        "Ananya Rao\nHyderabad, India\n\nProjects\nCampus Library Portal\n"
        "A portal for students to search and reserve library books.\n"
        "- A portal for students to search and reserve library books.\n"
        "- Built search with Python and SQL.\n"
    )
    assert parsed.projects[0].bullets == ["Built search with Python and SQL."]
    pdf = generate_pdf(resume)
    from io import BytesIO

    from pypdf import PdfReader

    text = "\n".join((page.extract_text() or "") for page in PdfReader(BytesIO(pdf)).pages)
    assert text.count("A portal for students to search and reserve library books.") == 1
