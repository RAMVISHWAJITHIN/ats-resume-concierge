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
