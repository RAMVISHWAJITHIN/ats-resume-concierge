"""ATS-friendly single-column resume templates."""

from __future__ import annotations

from app.generation.fonts import SANS, SERIF

TEMPLATES = {
    "professional_classic": {
        "id": "professional_classic",
        "name": "Professional Classic",
        "description": "Traditional serif headings, conservative spacing, and a clear chronology.",
        "font": SERIF,
        "family": SERIF,
        "accent": "#111111",
        "heading_case": "upper",
    },
    "modern_minimal": {
        "id": "modern_minimal",
        "name": "Modern Minimal",
        "description": "Same geometry as Professional Classic with a sans-serif pair and quieter accent.",
        "font": SANS,
        "family": SANS,
        "accent": "#111111",
        "heading_case": "upper",
    },
    "technical_developer": {
        "id": "technical_developer",
        "name": "Technical Developer",
        "description": "Skills and projects kept easy for ATS parsers to read.",
        "font": SANS,
        "family": SANS,
        "accent": "#111111",
        "heading_case": "upper",
    },
    "fresh_graduate": {
        "id": "fresh_graduate",
        "name": "Fresh Graduate",
        "description": "Education and projects first, without decorative graphics.",
        "font": SANS,
        "family": SANS,
        "accent": "#111111",
        "heading_case": "title",
    },
    "experienced_professional": {
        "id": "experienced_professional",
        "name": "Experienced Professional",
        "description": "Experience-forward layout with standard dates.",
        "font": SERIF,
        "family": SERIF,
        "accent": "#111111",
        "heading_case": "upper",
    },
    "executive": {
        "id": "executive",
        "name": "Executive",
        "description": "Summary and leadership scope first, still single-column.",
        "font": SERIF,
        "family": SERIF,
        "accent": "#111111",
        "heading_case": "upper",
    },
    "academic": {
        "id": "academic",
        "name": "Academic",
        "description": "Education, research, and publications-friendly headings.",
        "font": SERIF,
        "family": SERIF,
        "accent": "#111111",
        "heading_case": "title",
    },
}

HEADINGS = {
    "summary": "Summary",
    "experience": "Experience",
    "projects": "Projects",
    "skills": "Technical Skills",
    "education": "Education",
    "certifications": "Certifications",
    "achievements": "Achievements",
    "publications": "Publications",
    "key_strengths": "Key Strengths",
    "strengths": "Strengths",
    "core_competencies": "Core Competencies",
    "soft_skills": "Soft Skills",
    "languages": "Languages",
    "interests": "Interests",
}


def list_templates() -> list[dict[str, str]]:
    return [
        {
            "id": item["id"],
            "name": item["name"],
            "description": item["description"],
            "font": item["font"],
            "accent": item["accent"],
        }
        for item in TEMPLATES.values()
    ]


def get_template(template_id: str) -> dict[str, str]:
    return TEMPLATES.get(template_id, TEMPLATES["professional_classic"])


def section_order(template_id: str) -> list[str]:
    if template_id == "fresh_graduate":
        return ["summary", "education", "projects", "experience", "skills", "certifications", "achievements"]
    if template_id == "academic":
        return ["summary", "education", "experience", "projects", "achievements", "skills", "certifications"]
    if template_id == "executive":
        return ["summary", "experience", "achievements", "skills", "education", "certifications", "projects"]
    if template_id == "technical_developer":
        return ["summary", "skills", "experience", "projects", "education", "certifications", "achievements"]
    return ["summary", "experience", "projects", "skills", "education", "certifications", "achievements"]


def section_heading(key: str, template: dict[str, str]) -> str:
    label = HEADINGS.get(key, key.replace("_", " ").title())
    if template.get("heading_case") == "title":
        return label
    return label.upper()
