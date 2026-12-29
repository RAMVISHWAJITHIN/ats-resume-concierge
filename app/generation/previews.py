"""Cached synthetic template previews. No candidate data is stored."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from app.generation.documents import fit_resume
from app.generation.sample import SAMPLE_RESUME
from app.generation.templates import TEMPLATES

STATIC_DIR = Path(__file__).resolve().parent / "static" / "templates"


def _png_from_pdf(pdf_bytes: bytes) -> bytes | None:
    if not shutil.which("pdftoppm"):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / "preview.pdf"
        pdf_path.write_bytes(pdf_bytes)
        prefix = Path(tmp) / "preview"
        subprocess.run(
            ["pdftoppm", "-png", "-r", "120", "-f", "1", "-l", "1", str(pdf_path), str(prefix)],
            check=True,
            capture_output=True,
        )
        png_path = Path(tmp) / "preview-1.png"
        if png_path.exists():
            return png_path.read_bytes()
    return None


@lru_cache(maxsize=16)
def sample_pdf(template_id: str) -> bytes:
    if template_id not in TEMPLATES:
        template_id = "professional_classic"
    static_pdf = STATIC_DIR / f"{template_id}.pdf"
    if static_pdf.exists():
        return static_pdf.read_bytes()
    return fit_resume(SAMPLE_RESUME, template_id)["pdf"]


@lru_cache(maxsize=16)
def sample_png(template_id: str) -> bytes:
    if template_id not in TEMPLATES:
        template_id = "professional_classic"
    static_png = STATIC_DIR / f"{template_id}.png"
    if static_png.exists():
        return static_png.read_bytes()
    png = _png_from_pdf(sample_pdf(template_id))
    if png:
        return png
    raise FileNotFoundError("Template preview image is not available.")
