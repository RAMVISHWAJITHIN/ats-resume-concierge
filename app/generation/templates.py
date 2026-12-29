"""ATS-friendly single-column resume templates."""

from __future__ import annotations

TEMPLATES = {
    "professional_classic": {
        "id": "professional_classic",
        "name": "Professional Classic",
        "description": "Traditional headings, conservative spacing, and a clear chronology.",
        "font": "Times-Roman",
        "accent": "#1f2933",
    },
    "modern_minimal": {
        "id": "modern_minimal",
        "name": "Modern Minimal",
        "description": "Generous whitespace with simple section rules.",
        "font": "Helvetica",
        "accent": "#111827",
    },
    "technical_developer": {
        "id": "technical_developer",
        "name": "Technical Developer",
        "description": "Skills and projects kept easy for ATS parsers to read.",
        "font": "Courier",
        "accent": "#0f172a",
    },
    "fresh_graduate": {
        "id": "fresh_graduate",
        "name": "Fresh Graduate",
        "description": "Education and projects first, without decorative graphics.",
        "font": "Helvetica",
        "accent": "#1e3a5f",
    },
    "experienced_professional": {
        "id": "experienced_professional",
        "name": "Experienced Professional",
        "description": "Experience-forward layout with standard dates.",
        "font": "Times-Roman",
        "accent": "#1f2937",
    },
    "executive": {
        "id": "executive",
        "name": "Executive",
        "description": "Summary and leadership scope first, still single-column.",
        "font": "Times-Roman",
        "accent": "#111111",
    },
    "academic": {
        "id": "academic",
        "name": "Academic",
        "description": "Education, research, and publications-friendly headings.",
        "font": "Times-Roman",
        "accent": "#1e293b",
    },
}


def list_templates() -> list[dict[str, str]]:
    return list(TEMPLATES.values())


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
