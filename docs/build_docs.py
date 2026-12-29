#!/usr/bin/env python3
"""Build the project documentation PDF from the Markdown source.

Docs-only dependencies, not used by the application:
  pip install weasyprint markdown pygments
  Diagram sources live in docs/diagrams/*.mmd. The build writes matching SVG files.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

import markdown
from weasyprint import HTML

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "ATS_Resume_Concierge_Documentation.md"
PDF = ROOT / "ATS_Resume_Concierge_Documentation.pdf"
DIAGRAMS = ROOT / "diagrams"
PREVIEW_DIR = ROOT / "previews" / "documentation"

CSS = """
@page {
  size: A4;
  margin: 18mm 16mm 20mm 16mm;
  background: #f7f3ec;
  @top-left {
    content: "ATS Resume Concierge";
    color: #5c564c;
    font-size: 9pt;
    font-family: "Liberation Sans", sans-serif;
  }
  @top-right {
    content: "Documentation v1.0";
    color: #5c564c;
    font-size: 9pt;
    font-family: "Liberation Sans", sans-serif;
  }
  @bottom-center {
    content: counter(page);
    color: #1f2421;
    font-size: 9pt;
    font-family: "Liberation Sans", sans-serif;
  }
}
@page:first {
  margin: 0;
  @top-left { content: none; }
  @top-right { content: none; }
  @bottom-center { content: none; }
}
html, body {
  background: #f7f3ec;
  color: #1f2421;
  font-family: "Liberation Sans", sans-serif;
  font-size: 10.5pt;
  line-height: 1.45;
}
.cover {
  page-break-after: always;
  min-height: 297mm;
  padding: 42mm 22mm;
  background: #f7f3ec;
  color: #1f2421;
}
.cover .eyebrow {
  color: #0f6e56;
  font-size: 11pt;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  margin: 0 0 18mm;
}
.cover h1 {
  font-size: 32pt;
  line-height: 1.05;
  margin: 0 0 6mm;
  color: #1f2421;
}
.cover .subtitle {
  font-size: 14pt;
  color: #3d4742;
  margin: 0 0 16mm;
}
.cover a { color: #0f6e56; }
.cover .meta { margin-top: 28mm; color: #3d4742; }
h1, h2, h3 { color: #1f2421; page-break-after: avoid; break-after: avoid; }
h2 + p, h3 + p, h2 + table, h3 + table, h3 + pre, p + pre, p + table { break-before: avoid; page-break-before: avoid; }
h1 { font-size: 18pt; margin: 0 0 4mm; }
h2 { font-size: 14.5pt; margin: 7mm 0 3mm; color: #0f6e56; }
h3 { font-size: 12pt; margin: 5mm 0 2mm; }
p, li { orphans: 3; widows: 3; }
a { color: #0f6e56; }
.toc { page-break-after: always; }
.toc h1 { margin-bottom: 4mm; }
.toc ol { padding-left: 0; list-style: none; }
.toc li { margin: 1.6mm 0; }
.toc a { color: #1f2421; text-decoration: none; }
.toc a::after {
  content: leader(".") target-counter(attr(href), page);
  color: #5c564c;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 3mm 0 5mm;
  font-size: 9pt;
  page-break-inside: auto;
}
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
th, td {
  border: 0.3pt solid #d9d0c1;
  padding: 1.6mm 2mm;
  vertical-align: top;
  text-align: left;
  overflow-wrap: break-word;
}
th { background: #e7f2ee; color: #1f2421; }
pre, code {
  font-family: "Liberation Mono", monospace;
  font-size: 8.4pt;
}
pre {
  background: #fffaf3;
  border: 0.3pt solid #d9d0c1;
  border-radius: 2mm;
  padding: 3mm;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  page-break-inside: avoid;
}
img {
  display: block;
  width: 100%;
  max-width: 100%;
  max-height: 185mm;
  height: auto;
  object-fit: contain;
  margin: 3mm auto 5mm;
}
.diagram {
  page-break-inside: avoid;
  break-before: avoid;
  margin: 3mm 0 6mm;
}
#ai-integration { break-before: page; page-break-before: always; }
"""


def _svg(width: int, height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" fill="#f7f3ec"/>'
        f"{body}</svg>\n"
    )


def _box(x: int, y: int, w: int, h: int, lines: list[str]) -> str:
    text = []
    start = y + h / 2 - (len(lines) - 1) * 9
    for index, line in enumerate(lines):
        text.append(
            f'<text x="{x + w / 2}" y="{start + index * 18}" text-anchor="middle" '
            f'font-family="Liberation Sans, sans-serif" font-size="14" fill="#1f2421">{html.escape(line)}</text>'
        )
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#ffffff" stroke="#1f2421" stroke-width="1.5"/>'
        + "".join(text)
    )


def _arrow(x1: int, y1: int, x2: int, y2: int, label: str = "") -> str:
    mid_x = (x1 + x2) / 2
    mid_y = (y1 + y2) / 2 - 6
    caption = ""
    if label:
        caption = (
            f'<text x="{mid_x}" y="{mid_y}" text-anchor="middle" '
            f'font-family="Liberation Sans, sans-serif" font-size="12" fill="#3d4742">{html.escape(label)}</text>'
        )
    return (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#1f2421" stroke-width="1.5" marker-end="url(#arrow)"/>'
        + caption
    )


def render_diagrams() -> None:
    marker = (
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        '<path d="M 0 0 L 10 5 L 0 10 z" fill="#1f2421"/></marker></defs>'
    )
    diagrams = {
        "architecture.svg": _svg(
            900,
            300,
            marker
            + _box(24, 36, 200, 72, ["Browser UI", "vanilla TypeScript"])
            + _box(350, 36, 200, 72, ["FastAPI", "same origin /api"])
            + _box(676, 36, 200, 72, ["Parse, score, tailor,", "validate, render"])
            + _box(676, 196, 200, 72, ["Gemini primary,", "fallback, optional Groq"])
            + _box(350, 196, 200, 72, ["PDF and DOCX", "ReportLab, python-docx"])
            + _arrow(224, 72, 350, 72)
            + '<text x="287" y="58" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="12" fill="#3d4742">JSON or multipart</text>'
            + _arrow(550, 72, 676, 72)
            + _arrow(776, 108, 776, 196)
            + '<text x="792" y="158" font-family="Liberation Sans, sans-serif" font-size="12" fill="#3d4742">model call</text>'
            + _arrow(676, 232, 550, 232)
            + '<text x="613" y="220" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="12" fill="#3d4742">documents</text>'
            + _arrow(350, 232, 124, 108)
            + '<text x="168" y="188" font-family="Liberation Sans, sans-serif" font-size="12" fill="#3d4742">preview or download</text>',
        ),
        "ai-fallback.svg": _svg(
            760,
            430,
            marker
            + _box(270, 16, 220, 48, ["AI request"])
            + _box(270, 90, 220, 48, ["GOOGLE_API_KEY set?"])
            + _box(40, 170, 200, 56, ["Deterministic", "evidence-preserving result"])
            + _box(500, 170, 220, 56, ["Gemini primary", "with retry and backoff"])
            + _box(500, 260, 220, 48, ["Gemini fallback model"])
            + _box(500, 340, 220, 48, ["Optional Groq model"])
            + _box(40, 340, 200, 48, ["Return result"])
            + _arrow(380, 64, 380, 90)
            + _arrow(270, 114, 140, 170, "no")
            + _arrow(490, 114, 610, 170, "yes")
            + _arrow(610, 226, 610, 260, "failure")
            + _arrow(610, 308, 610, 340, "failure")
            + _arrow(500, 364, 240, 364, "success or final fallback"),
        ),
        "pipeline.svg": _svg(
            520,
            520,
            marker
            + _box(140, 12, 240, 44, ["Upload or paste resume"])
            + _box(140, 76, 240, 44, ["Upload checks and security"])
            + _box(140, 140, 240, 44, ["Structured resume"])
            + _box(140, 204, 240, 44, ["Job description analysis"])
            + _box(140, 268, 240, 44, ["Baseline ATS score"])
            + _box(140, 332, 240, 44, ["Tailor, then optional AI"])
            + _box(140, 396, 240, 44, ["Claim validation and re-score"])
            + _box(140, 460, 240, 44, ["Template PDF and DOCX"])
            + "".join(_arrow(260, y + 4, 260, y + 16) for y in (56, 120, 184, 248, 312, 376, 440)),
        ),
        "workflow.svg": _svg(
            640,
            470,
            marker
            + _box(170, 16, 300, 44, ["Open the site"])
            + _box(170, 84, 300, 44, ["Upload or paste the resume"])
            + _box(170, 152, 300, 44, ["Paste or upload the job description"])
            + _box(170, 220, 300, 44, ["Start optimization and poll"])
            + _box(170, 288, 300, 44, ["Review score, diff, and preview"])
            + _box(24, 384, 280, 60, ["Download PDF, DOCX,", "Markdown, or TXT"])
            + _box(336, 384, 280, 60, ["Optional analyze, match,", "cover letter, interview"])
            + _arrow(320, 64, 320, 80)
            + _arrow(320, 132, 320, 148)
            + _arrow(320, 200, 320, 216)
            + _arrow(320, 268, 320, 284)
            + _arrow(250, 336, 164, 380)
            + _arrow(390, 336, 476, 380),
        ),
        "api-flow.svg": _svg(
            860,
            456,
            marker
            + _box(40, 16, 180, 44, ["Browser"])
            + _box(360, 16, 180, 44, ["FastAPI"])
            + _box(660, 16, 170, 44, ["In-memory job"])
            + _arrow(220, 108, 360, 108)
            + '<text x="290" y="96" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">POST /api/parse</text>'
            + _arrow(360, 148, 220, 148)
            + '<text x="290" y="136" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">resume and markdown</text>'
            + _arrow(220, 188, 360, 188)
            + '<text x="290" y="176" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">POST /api/optimize</text>'
            + _arrow(360, 228, 220, 228)
            + '<text x="290" y="216" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">job_id and queued</text>'
            + _arrow(540, 228, 660, 228)
            + '<text x="600" y="216" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">run job</text>'
            + _arrow(220, 268, 360, 268)
            + '<text x="290" y="256" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">GET /api/jobs/{job_id}</text>'
            + _arrow(360, 308, 220, 308)
            + '<text x="290" y="296" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">status and result</text>'
            + _arrow(220, 348, 360, 348)
            + '<text x="290" y="336" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">POST /api/preview</text>'
            + _arrow(360, 388, 220, 388)
            + '<text x="290" y="376" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">pdf_base64 and validation</text>'
            + _arrow(220, 428, 360, 428)
            + '<text x="290" y="416" text-anchor="middle" font-family="Liberation Sans, sans-serif" font-size="13" fill="#1f2421">POST /api/export</text>',
        ),
        "data-flow.svg": _svg(
            860,
            180,
            marker
            + _box(16, 50, 150, 70, ["Resume and", "job description"])
            + _box(210, 50, 170, 70, ["Contact details removed", "before the model prompt"])
            + _box(424, 50, 140, 70, ["Model JSON"])
            + _box(608, 50, 230, 70, ["Claim check, then render", "with contact restored"])
            + _arrow(166, 85, 210, 85)
            + _arrow(380, 85, 424, 85)
            + _arrow(564, 85, 608, 85),
        ),
    }
    for name, content in diagrams.items():
        (DIAGRAMS / name).write_text(content, encoding="utf-8")
    # Keep the Mermaid sources as the editable diagram inputs. The SVG files
    # above are the print renderings used by the PDF.


def slugify(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "section"


def build_html(markdown_text: str) -> str:
    body = markdown.markdown(
        markdown_text,
        extensions=["tables", "fenced_code", "sane_lists"],
    )
    headings: list[tuple[str, str]] = []

    def add_id(match: re.Match[str]) -> str:
        level, inner = match.group(1), match.group(2)
        ident = slugify(inner)
        plain = re.sub(r"<[^>]+>", "", inner)
        if level == "2" and (re.match(r"\d+\.", html.unescape(plain)) or plain.strip() == "Glossary"):
            headings.append((ident, plain))
        return f'<h{level} id="{ident}">{inner}</h{level}>'

    body = re.sub(r"<h([1-3])>(.*?)</h\1>", add_id, body, flags=re.S)
    body = body.replace("<img ", '<img class="diagram" ')
    # Drop the markdown title block; the cover page replaces it.
    body = re.sub(r"^.*?(?=<h2 )", "", body, count=1, flags=re.S)
    toc_items = "\n".join(
        f'<li><a href="#{ident}">{html.escape(title)}</a></li>' for ident, title in headings
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>ATS Resume Concierge Documentation</title>
  <style>{CSS}</style>
</head>
<body>
  <section class="cover">
    <p class="eyebrow">Project documentation</p>
    <h1>ATS Resume Concierge</h1>
    <p class="subtitle">AI-Powered Resume Optimization Platform</p>
    <p><a href="https://ats-resume-concierge.onrender.com">https://ats-resume-concierge.onrender.com</a></p>
    <div class="meta">
      <p>Documentation v1.0</p>
      <p>29 December 2026</p>
    </div>
  </section>
  <nav class="toc">
    <h1>Contents</h1>
    <ol>
      {toc_items}
    </ol>
  </nav>
  {body}
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-diagrams", action="store_true")
    args = parser.parse_args()
    if not args.skip_diagrams:
        render_diagrams()
    document = build_html(SOURCE.read_text(encoding="utf-8"))
    html_path = ROOT / ".documentation-build.html"
    html_path.write_text(document, encoding="utf-8")
    HTML(filename=str(html_path), base_url=str(ROOT)).write_pdf(
        str(PDF),
        metadata={
            "title": "ATS Resume Concierge Documentation",
            "authors": ["ATS Resume Concierge"],
        },
        pdf_variant="pdf/ua-1",
    )
    html_path.unlink(missing_ok=True)
    print(f"Wrote {PDF}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
