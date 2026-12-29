from app.features.career import match_jobs, skills_gap
from app.parsing.resume_parser import parse_resume_text

RESUME = """Jordan Hale
jordan.hale@example.com

Skills
React, Node, JS, Python

Experience
Frontend Engineer at Northwind
Jan 2022 - Present
- Built React screens and Node services.

Education
B.Tech Information Technology, 2020
"""

JD = """Frontend Engineer
Required: React, Node, JS, Python.
Bachelor's or Master's in Computer Science, Machine Learning, NLP or a related field.
"""


def test_react_node_js_resume_matches_jd() -> None:
    resume = parse_resume_text(RESUME)
    gap = skills_gap(resume, JD)
    matched = {item.lower() for item in gap["matched_required"]}
    assert {"react", "node.js", "javascript", "python"} <= matched or {"react", "node", "js", "python"} <= matched
    assert "python" in matched
    assert all("bachelor" not in item.lower() for item in gap["missing"])
    assert all("learn it before claiming it" not in item["note"].lower() for item in gap["learning_priorities"])
    notes = [item["note"] for item in gap["learning_priorities"]]
    assert len(notes) == len(set(notes)) or not notes
    assert gap["education_requirements"]
    assert gap["education_requirements"][0]["status"] == "met"


def test_degree_is_not_a_learning_priority() -> None:
    resume = parse_resume_text(RESUME)
    gap = skills_gap(resume, JD)
    skills = [item["skill"].lower() for item in gap["learning_priorities"]]
    assert all("bachelor" not in skill and "degree" not in skill for skill in skills)


def test_match_jobs_returns_matched_required() -> None:
    resume = parse_resume_text(RESUME)
    result = match_jobs(resume, [JD])
    matched = [item.lower() for item in result["matches"][0]["matched_required"]]
    assert "react" in matched
    assert "python" in matched
    assert all("bachelor" not in item for item in matched)
    assert result["matches"][0]["education_requirements"]
    assert "Job Title:" not in (result["matches"][0]["title"] or "")
