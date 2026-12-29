"""Shared font metrics and wrapping used by PDF and DOCX renderers."""

from __future__ import annotations

from reportlab.pdfbase import pdfmetrics

from app.generation.fonts import register_fonts, split_font_runs
from app.generation.model import Run


def string_width(text: str, font_name: str, size: float) -> float:
    register_fonts()
    if not text:
        return 0.0
    return float(pdfmetrics.stringWidth(text, font_name, size))


def runs_width(runs: list[Run], family: str, size: float) -> float:
    total = 0.0
    for run in runs:
        for face, chunk in split_font_runs(run.text, family, bold=run.bold, italic=run.italic):
            total += string_width(chunk, face, size)
    return total


def wrap_text(text: str, font_name: str, size: float, width: float) -> list[str]:
    cleaned = " ".join(text.split())
    if not cleaned:
        return [""]
    if width <= 1:
        return [cleaned]
    words = cleaned.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if string_width(trial, font_name, size) <= width:
            current = trial
            continue
        if current:
            lines.append(current)
            current = ""
        if string_width(word, font_name, size) <= width:
            current = word
            continue
        chunk = ""
        for char in word:
            next_chunk = chunk + char
            if chunk and string_width(next_chunk, font_name, size) > width:
                lines.append(chunk)
                chunk = char
            else:
                chunk = next_chunk
        current = chunk
    if current:
        lines.append(current)
    return lines or [""]


def wrap_runs(runs: list[Run], family: str, size: float, width: float) -> list[list[Run]]:
    """Wrap mixed runs using the regular face of the family for measurement."""
    from app.generation.fonts import face_name

    text = "".join(run.text for run in runs)
    # Preserve run styling by wrapping the concatenated plain text, then re-slicing.
    lines = wrap_text(text, face_name(family), size, width)
    if len(runs) == 1 and not runs[0].bold and not runs[0].italic and not runs[0].link:
        return [[Run(text=line)] for line in lines]
    wrapped: list[list[Run]] = []
    remaining = [Run(text=run.text, bold=run.bold, italic=run.italic, link=run.link) for run in runs]
    for line in lines:
        need = len(line)
        piece: list[Run] = []
        while need > 0 and remaining:
            head = remaining[0]
            take = head.text[:need]
            if take:
                piece.append(Run(text=take, bold=head.bold, italic=head.italic, link=head.link))
            head.text = head.text[len(take) :]
            if head.text.startswith(" "):
                head.text = head.text[1:]
                need -= 1
            need -= len(take)
            if not head.text:
                remaining.pop(0)
        wrapped.append(piece or [Run(text="")])
        if remaining and remaining[0].text.startswith(" "):
            remaining[0].text = remaining[0].text.lstrip()
    return wrapped or [[Run(text="")]]


def decide_entry_row(
    left: list[Run],
    right: list[Run],
    family: str,
    left_size: float,
    right_size: float,
    content_width: float,
) -> dict[str, float | str | bool]:
    right_width = runs_width(right, family, right_size) if right else 0.0
    left_width = runs_width(left, family, left_size)
    if not right:
        return {
            "mode": "left_only",
            "left_width": content_width,
            "right_width": 0.0,
            "wrap_left": left_width > content_width,
        }
    if right_width > 0.35 * content_width:
        return {
            "mode": "stacked",
            "left_width": content_width,
            "right_width": right_width,
            "wrap_left": left_width > content_width,
        }
    if left_width + 12.0 + right_width <= content_width:
        return {
            "mode": "single",
            "left_width": content_width - right_width - 12.0,
            "right_width": right_width,
            "wrap_left": False,
        }
    left_col = max(24.0, content_width - right_width - 12.0)
    return {
        "mode": "wrapped",
        "left_width": left_col,
        "right_width": right_width,
        "wrap_left": True,
    }
