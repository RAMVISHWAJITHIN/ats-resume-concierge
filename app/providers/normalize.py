"""Normalize model JSON into the object shapes endpoints expect."""

from __future__ import annotations

from typing import Any

from app.providers.base import ModelOutputError


def _interview_list(value: Any) -> list[Any]:
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    if not isinstance(value, list):
        return []
    items: list[Any] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            items.append(item.strip())
        elif isinstance(item, dict):
            question = item.get("question") or item.get("text") or item.get("prompt")
            if isinstance(question, str) and question.strip():
                items.append(
                    {
                        "question": question.strip(),
                        "why": str(item.get("why") or item.get("reason") or "").strip(),
                        "answer_points": _string_list(item.get("answer_points") or item.get("points") or []),
                    }
                )
    return items


def _string_list(value: Any) -> list[str]:
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    if isinstance(value, list):
        items: list[str] = []
        for item in value:
            if isinstance(item, str) and item.strip():
                items.append(item.strip())
            elif isinstance(item, dict):
                text = item.get("question") or item.get("text") or item.get("bullet")
                if isinstance(text, str) and text.strip():
                    items.append(text.strip())
        return items
    return []


def _role_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    if value and all(isinstance(item, str) for item in value):
        return [{"bullets": [item for item in value if item.strip()]}]
    roles: list[dict[str, Any]] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            roles.append({"bullets": [item.strip()]})
        elif isinstance(item, dict):
            bullets = item.get("bullets")
            if isinstance(bullets, str):
                bullets = [bullets]
            roles.append({**item, "bullets": _string_list(bullets)})
        elif isinstance(item, list):
            roles.append({"bullets": _string_list(item)})
    return roles


def normalize_model_payload(schema_name: str, data: Any) -> dict[str, Any]:
    if isinstance(data, list):
        if schema_name == "interview":
            data = {"technical": _interview_list(data)}
        elif schema_name in {"enhance_bullets", "tailored_resume"}:
            data = {"experience": _role_list(data)}
        elif schema_name == "summary" and data and isinstance(data[0], str):
            data = {"summary": data[0]}
        elif schema_name == "cover_letter" and data and isinstance(data[0], str):
            data = {"paragraphs": [str(item) for item in data], "cover_letter": "\n\n".join(str(item) for item in data)}
        else:
            raise ModelOutputError("The model returned a JSON array where an object was required.")
    if not isinstance(data, dict):
        raise ModelOutputError("The model returned a non-object JSON payload.")

    if schema_name in {"enhance_bullets", "tailored_resume"}:
        if "experience" in data:
            data["experience"] = _role_list(data.get("experience"))
        if "projects" in data:
            data["projects"] = _role_list(data.get("projects"))
    if schema_name == "interview":
        for key in ["technical", "behavioral", "project", "role", "frameworks"]:
            if key in data:
                data[key] = _interview_list(data.get(key))
        if not any(data.get(key) for key in ["technical", "behavioral", "project", "role", "frameworks"]):
            raise ModelOutputError("The model returned no usable interview questions.")
    if schema_name == "summary" and not str(data.get("summary") or "").strip():
        raise ModelOutputError("The model returned an empty summary.")
    if schema_name == "cover_letter":
        paragraphs = _string_list(data.get("paragraphs"))
        letter = str(data.get("cover_letter") or "").strip()
        if paragraphs and not letter:
            letter = "\n\n".join(paragraphs)
        if letter and not paragraphs:
            paragraphs = [part.strip() for part in letter.split("\n\n") if part.strip()]
        if not letter:
            raise ModelOutputError("The model returned an empty cover letter.")
        data["paragraphs"] = paragraphs
        data["cover_letter"] = letter
    if schema_name == "linkedin" and "experience_bullets" in data:
        data["experience_bullets"] = _string_list(data.get("experience_bullets"))
    return data
