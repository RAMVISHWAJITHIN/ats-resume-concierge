"""JSON schemas requested from Gemini for each structured endpoint."""

from __future__ import annotations

from typing import Any

INTERVIEW_ITEM = {
    "type": "object",
    "properties": {
        "question": {"type": "string"},
        "why": {"type": "string"},
        "answer_points": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["question"],
}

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
        "properties": {
            "cover_letter": {"type": "string"},
            "paragraphs": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["paragraphs"],
    },
    "interview": {
        "type": "object",
        "properties": {
            "technical": {"type": "array", "items": INTERVIEW_ITEM},
            "behavioral": {"type": "array", "items": INTERVIEW_ITEM},
            "project": {"type": "array", "items": INTERVIEW_ITEM},
            "role": {"type": "array", "items": INTERVIEW_ITEM},
            "frameworks": {"type": "array", "items": INTERVIEW_ITEM},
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


def iter_schema_nodes(node: Any, path: str = "$") -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    if isinstance(node, dict):
        found.append((path, node))
        for key, value in node.items():
            found.extend(iter_schema_nodes(value, f"{path}.{key}"))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(iter_schema_nodes(value, f"{path}[{index}]"))
    return found


def schema_issues(schema: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    for path, node in iter_schema_nodes(schema):
        node_type = node.get("type")
        if node_type == "array" and "items" not in node:
            issues.append(f"{path}: array is missing items")
        if node_type == "object" and "properties" not in node and path != "$":
            # Nested objects used as array items must declare properties.
            if path.endswith(".items"):
                issues.append(f"{path}: object items are missing properties")
        for banned in ("anyOf", "oneOf", "allOf", "$ref", "additionalProperties"):
            if banned in node:
                issues.append(f"{path}: unsupported Gemini construct {banned}")
    return issues
