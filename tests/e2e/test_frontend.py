from __future__ import annotations

import os
import socket
import subprocess
import time
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def server() -> str:
    dist = ROOT / "frontend" / "dist" / "index.html"
    if not dist.exists():
        pytest.skip("Frontend dist is missing; run make frontend first")
    port = _free_port()
    env = os.environ.copy()
    env["ENVIRONMENT"] = "development"
    env["RATE_LIMIT_PER_MINUTE"] = "200"
    env["RATE_LIMIT_AI_PER_HOUR"] = "200"
    proc = subprocess.Popen(
        ["uv", "run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT,
        env=env,
    )
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            import urllib.request

            urllib.request.urlopen(url + "/api/health", timeout=0.5)
            break
        except Exception:
            time.sleep(0.2)
    else:
        proc.kill()
        pytest.fail("Server did not start")
    yield url
    proc.terminate()
    proc.wait(timeout=10)


def test_landing_and_optimize_flow(server: str) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(server)
        assert page.get_by_role("heading", name="Your next opportunity starts with a better resume.").is_visible()
        page.get_by_role("button", name="Optimize My Resume").click()
        page.get_by_label("Or paste resume text").fill(
            "Alex Rivera\nalex.rivera@example.com\n\nSkills\nPython, FastAPI, PostgreSQL\n\nExperience\nEngineer at Northwind\nJan 2021 - Present\n- Developed FastAPI services.\n\nEducation\nB.S. Software Engineering, 2018\n"
        )
        page.get_by_label("Or paste job description").fill(
            "Senior Backend Engineer\nRequired: Python, FastAPI, PostgreSQL.\n"
        )
        page.get_by_role("button", name="Tailor My Resume").click()
        page.get_by_text("Optimized estimate").wait_for(timeout=20000)
        assert page.get_by_role("button", name="Download PDF").is_visible()
        page.get_by_text("Validation", exact=False).wait_for(timeout=15000)
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.get_by_role("heading", name="Optimize your resume").is_visible()
        browser.close()


def test_error_state_without_resume(server: str) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(server + "/optimize")
        page.get_by_role("button", name="Tailor My Resume").click()
        page.get_by_role("alert").wait_for()
        assert "resume" in page.get_by_role("alert").inner_text().lower()
        browser.close()


def test_templates_select_optimize_and_export(server: str) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(server + "/templates")
        page.get_by_role("heading", name="Templates").wait_for()
        page.get_by_role("button", name="Use this template").nth(2).click()
        page.get_by_role("heading", name="Optimize your resume").wait_for()
        selected = page.locator("#template").input_value()
        assert selected
        page.reload()
        page.get_by_role("heading", name="Optimize your resume").wait_for()
        assert page.locator("#template").input_value() == selected
        page.get_by_label("Or paste resume text").fill(
            "Alex Rivera\nalex.rivera@example.com\n\nSkills\nPython, FastAPI, PostgreSQL\n\nExperience\nEngineer at Northwind\nJan 2021 - Present\n- Developed FastAPI services.\n\nEducation\nB.S. Software Engineering, 2018\n"
        )
        page.get_by_label("Or paste job description").fill(
            "Senior Backend Engineer\nRequired: Python, FastAPI, PostgreSQL.\n"
        )
        page.get_by_role("button", name="Tailor My Resume").click()
        page.get_by_text("Optimized estimate").wait_for(timeout=20000)
        with page.expect_download() as download_info:
            page.get_by_role("button", name="Download PDF").click()
        download = download_info.value
        assert download.suggested_filename.endswith(".pdf")
        browser.close()


def test_template_buttons_do_not_overlap(server: str) -> None:
    from playwright.sync_api import sync_playwright

    widths = [1440, 1024, 768, 375]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(server + "/templates")
        page.get_by_role("heading", name="Templates").wait_for()
        page.locator(".template-card").first.wait_for()
        for width in widths:
            page.set_viewport_size({"width": width, "height": 900})
            cards = page.locator(".template-card")
            assert cards.count() >= 1
            for index in range(cards.count()):
                card = cards.nth(index)
                use = card.get_by_role("button", name="Use this template")
                download = card.get_by_role("link", name="Download sample PDF")
                use_box = use.bounding_box()
                download_box = download.bounding_box()
                card_box = card.bounding_box()
                assert use_box and download_box and card_box
                overlap = not (
                    use_box["x"] + use_box["width"] <= download_box["x"]
                    or download_box["x"] + download_box["width"] <= use_box["x"]
                    or use_box["y"] + use_box["height"] <= download_box["y"]
                    or download_box["y"] + download_box["height"] <= use_box["y"]
                )
                assert not overlap, f"Template buttons overlap at {width}px"
                assert use_box["x"] >= card_box["x"] - 1
                assert download_box["x"] + download_box["width"] <= card_box["x"] + card_box["width"] + 1
        browser.close()


def test_interview_prep_renders_cards(server: str) -> None:
    from playwright.sync_api import sync_playwright

    payload = {
        "llm_used": False,
        "questions": {
            "technical": [
                {
                    "question": "Walk through a project where you used FastAPI.",
                    "why": "The resume lists FastAPI.",
                    "answer_points": ["Use the Northwind role from the resume."],
                }
            ],
            "behavioral": ["Tell me about a difficult stakeholder situation."],
        },
    }

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.route("**/api/interview", lambda route: route.fulfill(status=200, content_type="application/json", body=__import__("json").dumps(payload)))
        page.goto(server + "/interview")
        page.get_by_label("Or paste resume text").fill("Alex Rivera\nalex.rivera@example.com\nSkills\nFastAPI\n")
        page.get_by_label("Job description").fill("Backend engineer")
        page.get_by_role("button", name="Prepare questions").click()
        page.locator("summary", has_text="Walk through a project where you used FastAPI.").wait_for(timeout=10000)
        assert page.get_by_text("Why this is asked:").first.is_visible()
        assert page.get_by_role("button", name="Copy all").is_visible()
        assert "{" not in page.locator("#tool-output").inner_text()
        browser.close()


def _write_resume(path: Path) -> None:
    path.write_text(
        "Alex Rivera\nalex.rivera@example.com\n\nSkills\nPython, FastAPI\n\nExperience\nEngineer at Northwind\nJan 2021 - Present\n- Developed FastAPI services.\n",
        encoding="utf-8",
    )


def test_interview_and_analyze_file_upload_and_chat_payload(server: str, tmp_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    resume_path = tmp_path / "alex-rivera.txt"
    _write_resume(resume_path)
    parse_payloads: list[str] = []
    chat_payloads: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        def capture_parse(route):
            parse_payloads.append(route.request.post_data or "")
            route.continue_()

        def capture_chat(route):
            chat_payloads.append(route.request.post_data_json or {})
            route.continue_()

        page.route("**/api/parse", capture_parse)
        page.route("**/api/chat", capture_chat)

        page.goto(server + "/interview")
        page.locator("#tool-resume-file").set_input_files(str(resume_path))
        page.get_by_label("Job description").fill("Backend engineer using FastAPI")
        page.get_by_role("button", name="Prepare questions").click()
        page.locator("summary").first.wait_for(timeout=15000)
        assert parse_payloads, "Interview upload never reached /api/parse"
        assert "alex-rivera.txt" in parse_payloads[-1] or "Alex Rivera" in parse_payloads[-1]
        assert page.locator("#tool-resume").input_value()

        page.goto(server + "/analyze")
        page.locator("#tool-resume-file").set_input_files(str(resume_path))
        page.get_by_role("button", name="Analyze resume").click()
        page.get_by_role("heading", name="Resume analysis").wait_for(timeout=15000)
        assert len(parse_payloads) >= 2

        page.locator("#chat-question").fill("What skills are listed?")
        page.get_by_role("button", name="Ask").click()
        page.get_by_role("heading", name="Answer").wait_for(timeout=15000)
        assert chat_payloads, "Chat request was not sent"
        assert chat_payloads[-1].get("question") == "What skills are listed?"
        browser.close()


def _assert_no_json(page) -> None:
    text = page.locator("#tool-output").inner_text()
    assert '{"' not in text
    assert "matched_required" not in text
    assert "learning_priorities" not in text


def test_analyze_shows_shared_loader(server: str) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        held: list = []

        def hold_analyze(route):
            held.append(route)

        page.route("**/api/analyze", hold_analyze)
        page.goto(server + "/analyze")
        page.locator("#tool-resume").fill("Jordan Hale\njordan.hale@example.com\nSkills\nPython\n")
        page.get_by_role("button", name="Analyze resume").click()
        loader = page.locator("#tool-loading .loading-state")
        loader.wait_for(timeout=5000)
        assert page.locator("#tool-loading .spinner").is_visible()
        assert page.locator("#tool-loading .skeleton").is_visible()
        assert page.locator("#run-analyze").is_disabled()
        assert page.get_by_text("Analyzing your resume…").is_visible()
        assert page.locator("#tool-resume").input_value().startswith("Jordan Hale")
        assert held, "Analyze request was not held"
        held[0].continue_()
        page.get_by_role("heading", name="Resume analysis").wait_for(timeout=15000)
        browser.close()


def test_result_pages_are_human_readable(server: str) -> None:
    from playwright.sync_api import sync_playwright

    resume = (
        "Jordan Hale\njordan.hale@example.com\n\nSkills\nReact, Node, JS, Python\n\n"
        "Experience\nFrontend Engineer at Northwind\nJan 2022 - Present\n- Built React screens.\n\n"
        "Education\nB.Tech Information Technology, 2020\n"
    )
    jd = "Frontend Engineer\nRequired: React, Node, JS, Python.\nBachelor's degree in Computer Science or a related field."

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        page.goto(server + "/analyze")
        page.locator("#tool-resume").fill(resume)
        page.get_by_role("button", name="Analyze resume").click()
        page.get_by_role("heading", name="Resume analysis").wait_for(timeout=15000)
        _assert_no_json(page)

        page.get_by_role("button", name="Generate summary").click()
        page.get_by_role("heading", name="Summary").wait_for(timeout=15000)
        _assert_no_json(page)

        page.get_by_role("button", name="Enhance bullets").click()
        page.get_by_role("heading", name="Enhanced bullets").wait_for(timeout=15000)
        _assert_no_json(page)

        page.get_by_role("button", name="LinkedIn optimizer").click()
        page.get_by_role("heading", name="LinkedIn").wait_for(timeout=15000)
        _assert_no_json(page)

        page.locator("#chat-question").fill("What skills are listed?")
        page.get_by_role("button", name="Ask").click()
        page.get_by_role("heading", name="Answer").wait_for(timeout=15000)
        _assert_no_json(page)

        page.goto(server + "/match")
        page.locator("#tool-resume").fill(resume)
        page.locator("#tool-jds").fill(jd)
        page.get_by_role("button", name="Compare jobs").click()
        page.get_by_text("% match").wait_for(timeout=15000)
        _assert_no_json(page)

        page.get_by_role("button", name="Skills gap").click()
        page.get_by_role("heading", name="Skills gap").wait_for(timeout=15000)
        page.get_by_text("Education requirement:").wait_for()
        _assert_no_json(page)

        page.goto(server + "/cover-letter")
        page.locator("#tool-resume").fill(resume)
        page.locator("#tool-jd").fill(jd)
        page.get_by_role("button", name="Generate cover letter").click()
        page.get_by_role("heading", name="Cover letter", exact=True).wait_for(timeout=15000)
        _assert_no_json(page)

        page.goto(server + "/interview")
        page.locator("#tool-resume").fill(resume)
        page.get_by_label("Job description").fill(jd)
        page.get_by_role("button", name="Prepare questions").click()
        page.locator("summary").first.wait_for(timeout=15000)
        _assert_no_json(page)
        browser.close()


def test_optimize_uploaded_inputs_persist_and_navigate_to_match(server: str, tmp_path: Path) -> None:
    import json

    from playwright.sync_api import sync_playwright
    from tests.conftest import make_docx, make_pdf

    resume_text = (
        "Alex Rivera\nalex.rivera@example.com\n\nSkills\nPython, FastAPI\n\n"
        "Experience\nEngineer at Northwind\nJan 2021 - Present\n- Developed FastAPI services.\n"
    )
    jd_text = "Senior Backend Engineer\nRequired: Python, FastAPI, PostgreSQL.\nKeep this JD after optimize."
    resume_path = tmp_path / "alex-rivera.pdf"
    jd_path = tmp_path / "backend-jd.docx"
    resume_path.write_bytes(make_pdf(resume_text))
    jd_path.write_bytes(make_docx(jd_text))

    score = {
        "total": 72,
        "qualification_total": 72,
        "weights": {},
        "subscores": {
            "required_keywords": 70,
            "technical_skills": 70,
            "experience": 70,
            "projects": 70,
            "education": 70,
            "formatting": 70,
        },
        "required_coverage": 70,
        "preferred_coverage": 50,
        "matched_required": ["Python"],
        "missing_required": [],
        "matched_preferred": [],
        "missing_preferred": [],
        "weak_bullets": [],
        "vague_language": [],
        "repeated_words": [],
        "recommendations": [],
        "disclaimer": "ATS scores are estimates.",
    }
    resume = {"contact": {"name": "Alex Rivera"}, "raw_text": resume_text}
    result = {
        "original": {"resume": resume, "markdown": resume_text, "score": score},
        "optimized": {
            "resume": resume,
            "markdown": resume_text,
            "score": score,
            "changes": [],
            "follow_up_questions": [],
        },
        "llm_used": False,
        "template_id": "professional_classic",
    }

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.route(
            "**/api/optimize",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"job_id": "mock-job", "status": "queued"}),
            ),
        )
        page.route(
            "**/api/jobs/**",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "job_id": "mock-job",
                        "status": "completed",
                        "percent": 100,
                        "message": "Optimization complete",
                        "result": result,
                    }
                ),
            ),
        )
        page.route(
            "**/api/preview",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"page_count": 1, "validation": {"passed": True, "issues": []}, "pdf_base64": ""}),
            ),
        )
        page.goto(server + "/optimize")
        page.locator("#resume-file").set_input_files(str(resume_path))
        page.locator("#jd-file").set_input_files(str(jd_path))
        page.get_by_role("button", name="Tailor My Resume").click()
        page.get_by_text("Optimized estimate").wait_for(timeout=20000)
        assert page.locator("#resume-text").input_value().strip()
        assert page.locator("#jd-text").input_value().strip()
        assert "Keep this JD after optimize." in page.locator("#jd-text").input_value()
        page.get_by_role("link", name="Job match").click()
        page.get_by_role("heading", name="Job match analyzer").wait_for()
        assert "Keep this JD after optimize." in page.locator("#tool-jds").input_value()
        browser.close()


def test_cover_letter_retry_does_not_rerun_optimize(server: str) -> None:
    import json

    from playwright.sync_api import sync_playwright

    resume = (
        "Alex Rivera\nalex.rivera@example.com\n\nSkills\nPython, FastAPI\n\n"
        "Experience\nEngineer at Northwind\nJan 2021 - Present\n- Developed FastAPI services.\n"
    )
    jd = "Backend Engineer\nRequired: Python, FastAPI.\n"
    score = {
        "total": 72,
        "qualification_total": 72,
        "weights": {},
        "subscores": {
            "required_keywords": 70,
            "technical_skills": 70,
            "experience": 70,
            "projects": 70,
            "education": 70,
            "formatting": 70,
        },
        "required_coverage": 70,
        "preferred_coverage": 50,
        "matched_required": ["Python"],
        "missing_required": [],
        "matched_preferred": [],
        "missing_preferred": [],
        "weak_bullets": [],
        "vague_language": [],
        "repeated_words": [],
        "recommendations": [],
        "disclaimer": "ATS scores are estimates.",
    }
    resume_payload = {"contact": {"name": "Alex Rivera"}, "raw_text": resume}
    optimize_result = {
        "original": {"resume": resume_payload, "markdown": resume, "score": score},
        "optimized": {
            "resume": resume_payload,
            "markdown": resume,
            "score": score,
            "changes": [],
            "follow_up_questions": [],
        },
        "llm_used": True,
        "ai_provider": "gemini",
        "template_id": "professional_classic",
    }
    cover_calls = {"count": 0}
    optimize_calls = {"count": 0}

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        def handle_optimize(route):
            optimize_calls["count"] += 1
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"job_id": "mock-job", "status": "queued"}),
            )

        held_cover: list = []

        def cover_body() -> str:
            return json.dumps(
                {
                    "cover_letter": "Dear Hiring Manager,\n\nI am applying for Backend Engineer.",
                    "paragraphs": ["I am applying for Backend Engineer."],
                    "llm_used": False,
                    "llm_notice": "The configured Gemini model is unavailable. Results use evidence-preserving wording from your resume, without Gemini rewriting.",
                    "ai_provider": None,
                }
            )

        def handle_cover(route):
            cover_calls["count"] += 1
            if cover_calls["count"] == 1:
                route.fulfill(status=200, content_type="application/json", body=cover_body())
                return
            held_cover.append(route)

        page.route("**/api/optimize", handle_optimize)
        page.route(
            "**/api/jobs/**",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "job_id": "mock-job",
                        "status": "completed",
                        "percent": 100,
                        "message": "Optimization complete",
                        "result": optimize_result,
                    }
                ),
            ),
        )
        page.route(
            "**/api/preview",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"page_count": 1, "validation": {"passed": True, "issues": []}, "pdf_base64": ""}),
            ),
        )
        page.route("**/api/cover-letter", handle_cover)
        page.goto(server + "/optimize")
        page.get_by_label("Or paste resume text").fill(resume)
        page.get_by_label("Or paste job description").fill(jd)
        page.get_by_role("button", name="Tailor My Resume").click()
        page.get_by_text("Optimized estimate").wait_for(timeout=20000)
        page.get_by_role("link", name="Cover letter").click()
        page.get_by_role("heading", name="Cover letter generator").wait_for()
        page.get_by_role("button", name="Generate cover letter").click()
        page.get_by_role("button", name="Retry with AI").wait_for(timeout=10000)
        page.get_by_role("button", name="Retry with AI").click()
        page.locator("#tool-loading .loading-state").wait_for(timeout=5000)
        assert held_cover, "Cover-letter retry request was not held"
        held_cover[0].fulfill(status=200, content_type="application/json", body=cover_body())
        page.get_by_role("button", name="Retry with AI").wait_for(timeout=10000)
        assert cover_calls["count"] >= 2
        assert optimize_calls["count"] == 1
        browser.close()


def _relative_luminance(rgb: str) -> float:
    channels = [int(part) for part in rgb.removeprefix("rgb(").removesuffix(")").split(",")]

    def channel(value: int) -> float:
        scaled = value / 255
        return scaled / 12.92 if scaled <= 0.04045 else ((scaled + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(value) for value in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(foreground: str, background: str) -> float:
    lighter = max(_relative_luminance(foreground), _relative_luminance(background))
    darker = min(_relative_luminance(foreground), _relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def test_appearance_panel_matches_portfolio_behavior(server: str) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        csp_errors: list[str] = []
        page.on(
            "console",
            lambda message: csp_errors.append(message.text)
            if "Content Security Policy" in message.text or "content security policy" in message.text.lower()
            else None,
        )
        page.goto(server + "/")
        page.evaluate("() => localStorage.clear()")
        page.reload()
        assert page.evaluate("() => document.documentElement.dataset.theme") == "default"
        page.get_by_role("button", name="Appearance").click()
        dialog = page.get_by_role("dialog", name="Appearance")
        dialog.wait_for()
        assert dialog.locator("h2").inner_text() == "Appearance"
        assert "Default · Default" in dialog.inner_text()
        page.wait_for_function(
            """() => {
              const playfair = document.querySelector('[data-font-id="playfair-display"]');
              const fira = document.querySelector('[data-font-id="fira-code"]');
              const preview = document.getElementById('ats-font-preview-link');
              return Boolean(
                playfair && fira && preview && preview.href.includes('text=')
                && getComputedStyle(playfair).fontFamily.includes('Playfair Display')
                && getComputedStyle(fira).fontFamily.includes('Fira Code')
                && document.fonts.check('16px "Playfair Display"', 'Playfair Display')
                && document.fonts.check('16px "Fira Code"', 'Fira Code')
              );
            }"""
        )
        chip_fonts = page.evaluate(
            """() => ({
              playfair: getComputedStyle(document.querySelector('[data-font-id="playfair-display"]')).fontFamily,
              fira: getComputedStyle(document.querySelector('[data-font-id="fira-code"]')).fontFamily,
              previewHref: document.getElementById('ats-font-preview-link')?.href || '',
              fullHref: document.getElementById('ats-font-link')?.href || '',
            })"""
        )
        assert "Playfair Display" in chip_fonts["playfair"]
        assert "Fira Code" in chip_fonts["fira"]
        assert "text=" in chip_fonts["previewHref"]
        assert chip_fonts["fullHref"] == ""
        page.locator("#appearance-search").fill("ocean")
        names = page.locator(".appearance-theme-name").all_inner_texts()
        assert names == ["Ocean", "Ocean & Sunset"]
        page.locator("#appearance-search").fill("")
        page.get_by_role("button", name="Dark", exact=True).click()
        dark_names = page.locator(".appearance-theme-name").all_inner_texts()
        assert dark_names
        assert all(
            page.locator("[data-theme-id]").nth(index).get_attribute("data-theme-id")
            in {
                "professional-dark",
                "corporate-blue",
                "slate",
                "midnight",
                "amoled",
                "graphite",
                "deep-purple",
                "cyberpunk",
                "neon-green",
                "dracula",
                "sunset",
                "ocean",
                "forest",
                "emerald",
                "cherry",
            }
            for index in range(len(dark_names))
        )
        page.locator('[data-theme-id="dracula"]').click()
        dialog.wait_for()
        colors = page.evaluate(
            """() => {
              const style = getComputedStyle(document.body);
              return {
                theme: document.documentElement.dataset.theme,
                background: style.backgroundColor,
                color: style.color,
                bgVar: getComputedStyle(document.documentElement).getPropertyValue('--bg').trim(),
              };
            }"""
        )
        assert colors["theme"] == "dracula"
        assert colors["bgVar"].lower() == "#282a36"
        assert _relative_luminance(colors["background"]) < 0.2
        assert _contrast(colors["color"], colors["background"]) >= 4.5
        page.get_by_role("button", name="Fira Code").click()
        page.wait_for_function("() => getComputedStyle(document.body).fontFamily.includes('Fira Code')")
        font_family = page.evaluate("() => getComputedStyle(document.body).fontFamily")
        assert "Fira Code" in font_family
        full_font = page.evaluate("() => document.getElementById('ats-font-link')?.href || ''")
        assert "family=Fira+Code" in full_font
        assert "text=" not in full_font

        page.locator(".appearance-panel").evaluate(
            """(panel) => {
              const focusable = [...panel.querySelectorAll('button, input')];
              focusable[focusable.length - 1].focus();
            }"""
        )
        page.keyboard.press("Tab")
        assert page.evaluate("() => document.activeElement && document.activeElement.closest('.appearance-panel') !== null")
        page.keyboard.press("Shift+Tab")
        assert page.evaluate("() => document.activeElement && document.activeElement.closest('.appearance-panel') !== null")

        page.keyboard.press("Escape")
        assert page.get_by_role("dialog", name="Appearance").count() == 0
        assert page.evaluate("() => document.activeElement && document.activeElement.id") == "appearance-toggle"

        page.reload()
        persisted = page.evaluate(
            """() => ({
              theme: document.documentElement.dataset.theme,
              font: document.documentElement.dataset.font,
              storedTheme: localStorage.getItem('portfolio_theme'),
              storedFont: localStorage.getItem('portfolio_font'),
              fontFamily: getComputedStyle(document.body).fontFamily,
            })"""
        )
        assert persisted["theme"] == "dracula"
        assert persisted["font"] == "fira-code"
        assert persisted["storedTheme"] == "dracula"
        assert persisted["storedFont"] == "fira-code"
        assert "Fira Code" in persisted["fontFamily"]

        page.get_by_role("button", name="Appearance").click()
        page.get_by_role("button", name="Reset to Default").click()
        reset = page.evaluate(
            """() => ({
              theme: document.documentElement.dataset.theme,
              font: document.documentElement.dataset.font,
              storedTheme: localStorage.getItem('portfolio_theme'),
              storedFont: localStorage.getItem('portfolio_font'),
            })"""
        )
        assert reset["theme"] == "default"
        assert reset["font"] == "default"
        assert reset["storedTheme"] is None
        assert reset["storedFont"] is None

        page.set_viewport_size({"width": 375, "height": 812})
        if page.get_by_role("dialog", name="Appearance").count() == 0:
            page.get_by_role("button", name="Appearance").click()
        panel = page.locator(".appearance-panel")
        panel.wait_for()
        box = panel.bounding_box()
        assert box
        assert box["width"] >= 340
        assert box["x"] >= 0
        assert box["x"] + box["width"] <= 376
        assert box["y"] + box["height"] <= 813
        assert page.locator(".appearance-header").is_visible()
        assert page.locator(".appearance-footer").is_visible()
        assert csp_errors == []
        browser.close()
