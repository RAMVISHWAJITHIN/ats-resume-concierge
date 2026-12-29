"""Inspect generated PDFs for page count, margins, overflow, and text preservation."""

from __future__ import annotations

import io
from typing import Any

from pypdf import PdfReader

from app.generation.layout import MIN_CONTENT_FONT, page_size
from app.generation.model import LayoutPlan


def _page_items(page: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    def visitor(text: str, cm: Any, tm: Any, font_dict: Any, font_size: float) -> None:
        if not text or not str(text).strip():
            return
        items.append(
            {
                "text": text,
                "x": float(cm[4]) + float(tm[4]),
                "y": float(cm[5]) + float(tm[5]),
                "size": float(font_size or 0),
            }
        )

    page.extract_text(visitor_text=visitor)
    return items


def inspect_pdf(
    pdf_bytes: bytes,
    plan: LayoutPlan,
    *,
    margin: float,
    page_name: str = "letter",
) -> dict[str, Any]:
    issues: list[str] = []
    if not pdf_bytes.startswith(b"%PDF"):
        return {"passed": False, "issues": ["PDF bytes are invalid."], "page_count": 0}
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        page_count = len(reader.pages)
    except Exception:
        return {"passed": False, "issues": ["PDF could not be parsed."], "page_count": 0}
    if page_count < 1:
        issues.append("Document has no pages.")
        return {"passed": False, "issues": issues, "page_count": 0}
    width, height = page_size(page_name)
    extracted_pages: list[str] = []
    last_items: list[dict[str, Any]] = []
    for index, page in enumerate(reader.pages):
        contents = page.get_contents()
        if contents is None or not hasattr(contents, "get_data"):
            issues.append(f"Page {index + 1} has no readable content stream.")
        else:
            try:
                if not contents.get_data():
                    issues.append(f"Page {index + 1} has an empty content stream.")
            except Exception:
                issues.append(f"Page {index + 1} content stream could not be read.")
        text = page.extract_text() or ""
        extracted_pages.append(text)
        if not text.strip():
            issues.append(f"Page {index + 1} is blank.")
        items = _page_items(page)
        last_items = items
        for item in items:
            footer = item["text"].startswith("Page ") and item["size"] <= 9.1
            if item["size"] and item["size"] < MIN_CONTENT_FONT - 0.05 and not footer:
                issues.append(f"Font size {item['size']:.2f} is below the 10 pt floor.")
                break
            if item["x"] < margin - 2.5:
                issues.append("Text extends into the left margin.")
                break
            if item["x"] > width - 8.0:
                issues.append("Text extends into the right margin.")
                break
            min_y = 12.0 if page_count == 1 else 16.0
            if item["y"] < min_y or item["y"] > height - margin + 8.0:
                issues.append("Text is clipped at the page edge.")
                break
    extracted = "\n".join(extracted_pages)
    compact = extracted.replace("\n", " ")
    missing = []
    for token in plan.expected_tokens:
        probe = " ".join(token.split())
        if len(probe) < 3:
            continue
        words = [word for word in probe.replace("•", " ").split() if len(word) > 2]
        if not words:
            continue
        if words[0] not in extracted or words[-1] not in extracted:
            if words[0] not in compact or words[-1] not in compact:
                missing.append(probe[:48])
    if missing:
        issues.append("Generated document is missing expected content.")
    name_tokens = [token for token in plan.expected_tokens[:1] if token.strip()]
    if plan.title and plan.title not in extracted and plan.title.split()[0] not in extracted:
        issues.append("Generated PDF is missing the candidate name.")
    elif name_tokens and name_tokens[0].split()[0] not in extracted:
        issues.append("Generated PDF is missing expected name text.")
    unique = list(dict.fromkeys(issues))
    last_fill = 1.0
    if last_items:
        ys = [item["y"] for item in last_items]
        used = max(ys) - min(ys)
        usable = height - (2 * margin)
        last_fill = max(0.0, min(1.0, used / usable if usable else 1.0))
    return {
        "passed": not unique,
        "issues": unique,
        "page_count": page_count,
        "last_page_fill": round(last_fill, 3),
        "extracted": extracted,
        "links": plan.links,
        "missing": missing,
    }


def inspect_docx_text(docx_bytes: bytes) -> str:
    from docx import Document

    document = Document(io.BytesIO(docx_bytes))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)
