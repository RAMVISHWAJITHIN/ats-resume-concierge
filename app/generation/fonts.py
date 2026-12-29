"""Bundled Liberation fonts and a DejaVu fallback for missing glyphs."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_DIR = Path(__file__).resolve().parent / "fonts"

SERIF = "Liberation Serif"
SANS = "Liberation Sans"
FALLBACK = "DejaVu Sans"

_REGISTERED = False


def font_path(filename: str) -> Path:
    path = FONT_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Bundled font is missing: {filename}")
    return path


def register_fonts() -> None:
    global _REGISTERED
    if _REGISTERED:
        return
    pairs = [
        (SERIF, "LiberationSerif-Regular.ttf"),
        (f"{SERIF}-Bold", "LiberationSerif-Bold.ttf"),
        (f"{SERIF}-Italic", "LiberationSerif-Italic.ttf"),
        (f"{SERIF}-BoldItalic", "LiberationSerif-BoldItalic.ttf"),
        (SANS, "LiberationSans-Regular.ttf"),
        (f"{SANS}-Bold", "LiberationSans-Bold.ttf"),
        (f"{SANS}-Italic", "LiberationSans-Italic.ttf"),
        (f"{SANS}-BoldItalic", "LiberationSans-BoldItalic.ttf"),
        (FALLBACK, "DejaVuSans.ttf"),
    ]
    for name, filename in pairs:
        pdfmetrics.registerFont(TTFont(name, str(font_path(filename))))
    pdfmetrics.registerFontFamily(
        SERIF,
        normal=SERIF,
        bold=f"{SERIF}-Bold",
        italic=f"{SERIF}-Italic",
        boldItalic=f"{SERIF}-BoldItalic",
    )
    pdfmetrics.registerFontFamily(
        SANS,
        normal=SANS,
        bold=f"{SANS}-Bold",
        italic=f"{SANS}-Italic",
        boldItalic=f"{SANS}-BoldItalic",
    )
    _REGISTERED = True


def face_name(family: str, *, bold: bool = False, italic: bool = False) -> str:
    if bold and italic:
        return f"{family}-BoldItalic"
    if bold:
        return f"{family}-Bold"
    if italic:
        return f"{family}-Italic"
    return family


@lru_cache(maxsize=16)
def _glyph_map(font_name: str) -> dict[int, int]:
    register_fonts()
    face = pdfmetrics.getFont(font_name).face
    return getattr(face, "charToGlyph", {})


def glyph_available(font_name: str, char: str) -> bool:
    if not char or char.isspace():
        return True
    mapping = _glyph_map(font_name)
    return ord(char) in mapping and mapping[ord(char)] != 0


def resolve_face(family: str, char: str, *, bold: bool = False, italic: bool = False) -> str:
    primary = face_name(family, bold=bold, italic=italic)
    if glyph_available(primary, char):
        return primary
    if glyph_available(FALLBACK, char):
        return FALLBACK
    return primary


def split_font_runs(
    text: str,
    family: str,
    *,
    bold: bool = False,
    italic: bool = False,
) -> list[tuple[str, str]]:
    if not text:
        return []
    runs: list[tuple[str, str]] = []
    current_face = resolve_face(family, text[0], bold=bold, italic=italic)
    buf = [text[0]]
    for char in text[1:]:
        face = resolve_face(family, char, bold=bold, italic=italic)
        if face == current_face:
            buf.append(char)
        else:
            runs.append((current_face, "".join(buf)))
            current_face = face
            buf = [char]
    runs.append((current_face, "".join(buf)))
    return runs
