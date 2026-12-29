"""JSON schemas requested from Gemini for each structured endpoint."""

from __future__ import annotations

from typing import Any

SCHEMAS: dict[str, dict[str, Any]] = {
    "tailored_resume": {
        "type": "object",
        "properties": {
            "summary": {"type": "string"},
            "technical_skills": {"type": "array", "items": {"type": "string"}},
            "experience": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "employer": {"type": "string"},
                        "bullets": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "projects": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "bullets": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "follow_up_questions": {"type": "array", "items": {"type": "string"}},
            "placeholders": {"type": "array", "items": {"type": "string"}},
        },
    },
    "enhance_bullets": {
        "type": "object",
        "properties": {
            "experience": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"bullets": {"type": "array", "items": {"type": "string"}}},
                },
            },
            "projects": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"bullets": {"type": "array", "items": {"type": "string"}}},
                },
            },
        },
    },
    "summary": {
        "type": "object",
        "properties": {
            "summary": {"type": "string"},
            "evidence": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["summary"],
    },
    "cover_letter": {
        "type": "object",
        "properties": {"cover_letter": {"type": "string"}},
        "required": ["cover_letter"],
    },
    "interview": {
        "type": "object",
        "properties": {
            "technical": {"type": "array", "items": {"type": "string"}},
            "behavioral": {"type": "array", "items": {"type": "string"}},
            "project": {"type": "array", "items": {"type": "string"}},
            "role": {"type": "array", "items": {"type": "string"}},
            "frameworks": {"type": "array", "items": {"type": "string"}},
        },
    },
    "linkedin": {
        "type": "object",
        "properties": {
            "headline": {"type": "string"},
            "about": {"type": "string"},
            "experience_bullets": {"type": "array", "items": {"type": "string"}},
        },
    },
}


def schema_for(name: str) -> dict[str, Any] | None:
    return SCHEMAS.get(name)
