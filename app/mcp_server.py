"""MCP tools for ATS Resume Concierge. Scoring is deterministic and never inflated."""

from __future__ import annotations

import re
from typing import Any

from mcp.server.fastmcp import FastMCP

from app.analysis.jd_analyzer import analyze_job_description
from app.scoring.ats import VAGUE_PHRASES, score_resume

mcp = FastMCP("ats_resume_tools")


@mcp.tool()
def extract_jd_keywords(jd_text: str) -> dict[str, Any]:
    """Analyze a job description for stated skills, seniority, and requirement categories.

    Args:
        jd_text: The full text of the job description.
    """
    analysis = analyze_job_description(jd_text)
    return {
        "title": analysis.title,
        "seniority": analysis.seniority,
        "requirements": [req.model_dump() for req in analysis.requirements],
        "responsibilities": analysis.responsibilities,
        "inferred_notes": analysis.inferred_notes,
        "note": "A keyword in the job description is not proof that a candidate has that skill.",
    }


@mcp.tool()
def verify_xyz_format(bullet_point: str) -> dict[str, Any]:
    """Check whether a bullet already contains an action and a metric from the source.

    Args:
        bullet_point: A single bullet point string from the resume.
    """
    has_metrics = bool(re.search(r"\d+%|\$\d+|\d+x|\b\d+\b", bullet_point))
    has_action = bool(
        re.search(
            r"^(Architected|Engineered|Developed|Implemented|Designed|Optimized|Created|Built|Led|Delivered|Automated)\b",
            bullet_point,
            re.IGNORECASE,
        )
    )
    return {
        "bullet": bullet_point,
        "has_metric_Y": has_metrics,
        "has_strong_action_Z": has_action,
        "xyz_supported_by_source": has_metrics and has_action,
        "suggestion": (
            "Keep the existing metric; do not invent a new one."
            if has_metrics
            else "Do not invent a metric. Ask the candidate if a real measure exists."
        ),
    }


@mcp.tool()
def calculate_ats_metrics(resume_text: str, jd_text: str) -> dict[str, Any]:
    """Calculate a deterministic ATS estimate. Scores are never padded or invented.

    Args:
        resume_text: The full resume text.
        jd_text: The target job description text.
    """
    score = score_resume(resume_text, jd_text)
    return {
        "estimated_ats_score": score.total,
        "qualification_score": score.qualification_total,
        "subscores": score.subscores.model_dump(),
        "missing_required": score.missing_required,
        "cliche_buzzwords_detected": score.vague_language,
        "disclaimer": score.disclaimer,
    }


@mcp.tool()
def get_action_verb_alternatives(overused_verb: str) -> list[str]:
    """Return stronger action verbs that do not imply fabricated scope.

    Args:
        overused_verb: The weak verb to replace (e.g. 'managed', 'worked on').
    """
    mapping = {
        "managed": ["Coordinated", "Maintained", "Directed", "Supervised", "Guided"],
        "worked on": ["Developed", "Implemented", "Built", "Contributed to", "Delivered"],
        "helped": ["Supported", "Collaborated", "Assisted", "Contributed"],
        "handled": ["Processed", "Resolved", "Completed", "Administered"],
        "responsible for": ["Owned", "Maintained", "Delivered", "Coordinated"],
    }
    return mapping.get(overused_verb.lower(), ["Developed", "Implemented", "Built", "Delivered"])


@mcp.tool()
def detect_vague_language(resume_text: str) -> dict[str, Any]:
    """Find vague resume phrases that should be evaluated in context.

    Args:
        resume_text: Resume text to scan.
    """
    lowered = resume_text.lower()
    found = [phrase for phrase in VAGUE_PHRASES if phrase in lowered]
    return {"vague_phrases": found, "count": len(found)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
