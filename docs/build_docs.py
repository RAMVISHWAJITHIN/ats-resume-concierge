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

EMERALD = "#0f6e56"
EMERALD_FILL = "#e5f3ee"
EMERALD_DECISION = "#f4fbf8"
CHARCOAL = "#1f2421"
MUTED = "#3d4742"
PAPER = "#f7f3ec"
LABEL_BG = "#fffaf3"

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
  height: 297mm;
  padding: 0 22mm 16mm;
  background: #f7f3ec;
  color: #1f2421;
  position: relative;
  overflow: hidden;
}
.cover-bar {
  height: 3.2mm;
  margin: 0 -22mm 16mm;
  background: #0f6e56;
}
.cover-main {
  padding-top: 62mm;
}
.wordmark {
  display: inline-block;
  width: 16mm;
  height: 16mm;
  margin: 0 0 8mm;
  border-radius: 3.2mm;
  background: #0f6e56;
  color: #f7f3ec;
  font-size: 11pt;
  font-weight: 700;
  letter-spacing: 0.04em;
  line-height: 16mm;
  text-align: center;
}
.cover .eyebrow {
  color: #0f6e56;
  font-size: 10.5pt;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  margin: 0 0 5mm;
}
.cover h1 {
  font-size: 32pt;
  line-height: 1.05;
  margin: 0 0 4mm;
  color: #1f2421;
}
.cover .subtitle {
  font-size: 14pt;
  color: #3d4742;
  margin: 0 0 4mm;
}
.cover .lede {
  max-width: 145mm;
  margin: 0;
  color: #3d4742;
  font-size: 11.5pt;
}
.cover-rule {
  width: 28mm;
  height: 0.6mm;
  margin: 8mm 0 0;
  background: #0f6e56;
}
.cover .meta {
  position: absolute;
  left: 22mm;
  right: 22mm;
  bottom: 16mm;
  border-top: 0.4pt solid #0f6e56;
  padding-top: 5mm;
  color: #3d4742;
}
.cover .meta p { margin: 0 0 1.4mm; }
.cover .meta .label {
  display: inline-block;
  width: 28mm;
  color: #0f6e56;
  font-size: 9pt;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.cover a { color: #0f6e56; }
h1, h2, h3 { color: #1f2421; page-break-after: avoid; break-after: avoid; }
h2 + p, h3 + p, h2 + table, h3 + table, h3 + pre, h2 + .diagram, h3 + .diagram,
p + pre, p + table, p + .diagram { break-before: avoid; page-break-before: avoid; }
h1 { font-size: 18pt; margin: 0 0 4mm; }
h2 {
  font-size: 16pt;
  margin: 0 0 4mm;
  padding-bottom: 1.5mm;
  border-bottom: 0.6pt solid #0f6e56;
  break-before: page;
  page-break-before: always;
}
h2 .chapter-number { color: #0f6e56; }
h3 { font-size: 12pt; margin: 5mm 0 2mm; color: #1f2421; }
p, li { orphans: 3; widows: 3; }
a { color: #0f6e56; }
.toc { page-break-after: always; }
.toc h1 { margin-bottom: 4mm; color: #1f2421; border: 0; }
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
  font-size: 8.3pt;
  page-break-inside: auto;
  border-top: 1.2pt solid #0f6e56;
  border-bottom: 0.6pt solid #0f6e56;
}
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
th, td {
  border: 0;
  border-bottom: 0.3pt solid #d5e6df;
  padding: 0.72mm 1.8mm;
  vertical-align: top;
  text-align: left;
  overflow-wrap: break-word;
}
th { background: #0f6e56; color: #f7f3ec; font-weight: 700; }
tbody tr:nth-child(even) td { background: #eef6f3; }
tbody tr:nth-child(odd) td { background: #fffaf3; }
pre, code {
  font-family: "Liberation Mono", monospace;
  font-size: 8.4pt;
}
code {
  background: #eef6f3;
  padding: 0 0.6mm;
}
pre {
  background: #fffaf3;
  border: 0.3pt solid #d5e6df;
  border-left: 2.2pt solid #0f6e56;
  border-radius: 1.5mm;
  padding: 3mm;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  page-break-inside: avoid;
}
pre code { background: transparent; padding: 0; }
img {
  display: block;
  width: 100%;
  max-width: 100%;
  max-height: 148mm;
  height: auto;
  object-fit: contain;
  margin: 3mm auto 4mm;
}
.diagram {
  page-break-inside: avoid;
  margin: 2mm 0 4mm;
}
"""


def _svg(width: int, height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>'
        f"{body}</svg>\n"
    )


def _marker() -> str:
    return (
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{EMERALD}"/></marker></defs>'
    )


def _text_lines(x: float, y: float, lines: list[str], size: int = 14) -> str:
    start = y - (len(lines) - 1) * (size * 0.55)
    parts = []
    for index, line in enumerate(lines):
        parts.append(
            f'<text x="{x}" y="{start + index * (size + 3)}" text-anchor="middle" '
            f'font-family="Liberation Sans, sans-serif" font-size="{size}" fill="{CHARCOAL}">'
            f"{html.escape(line)}</text>"
        )
    return "".join(parts)


def _box(x: int, y: int, w: int, h: int, lines: list[str]) -> str:
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{EMERALD_FILL}" '
        f'stroke="{EMERALD}" stroke-width="1.6"/>'
        + _text_lines(x + w / 2, y + h / 2 + 4, lines)
    )


def _decision(cx: int, cy: int, w: int, h: int, lines: list[str]) -> str:
    points = f"{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}"
    return (
        f'<polygon points="{points}" fill="{EMERALD_DECISION}" stroke="{EMERALD}" stroke-width="1.8"/>'
        + _text_lines(cx, cy + 4, lines, size=13)
    )


def _label(x: float, y: float, text: str, anchor: str = "middle") -> str:
    width = max(28, len(text) * 6.3 + 12)
    height = 16
    if anchor == "middle":
        left = x - width / 2
    elif anchor == "start":
        left = x
    else:
        left = x - width
    return (
        f'<rect x="{left:.1f}" y="{y - 12:.1f}" width="{width:.1f}" height="{height}" rx="3" '
        f'fill="{LABEL_BG}" stroke="#d5e6df" stroke-width="0.6"/>'
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
        f'font-family="Liberation Sans, sans-serif" font-size="12" fill="{MUTED}">{html.escape(text)}</text>'
    )


def _arrow(x1: float, y1: float, x2: float, y2: float) -> str:
    return (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{EMERALD}" '
        f'stroke-width="1.6" marker-end="url(#arrow)"/>'
    )


def render_diagrams() -> None:
    marker = _marker()
    diagrams = {
        "architecture.svg": _svg(
            960,
            292,
            marker
            + _box(20, 28, 210, 70, ["Browser UI", "vanilla TypeScript"])
            + _box(355, 28, 210, 70, ["FastAPI", "same origin /api"])
            + _box(690, 28, 210, 70, ["Parse, score, tailor,", "validate, render"])
            + _box(690, 196, 210, 70, ["Gemini primary,", "fallback, optional Groq"])
            + _box(355, 196, 210, 70, ["PDF and DOCX", "ReportLab, python-docx"])
            + _arrow(230, 63, 355, 63)
            + _label(292, 48, "JSON or multipart")
            + _arrow(565, 63, 690, 63)
            + _arrow(795, 98, 795, 196)
            + _label(812, 152, "when a key is set", anchor="start")
            + _arrow(690, 98, 565, 196)
            + _label(700, 168, "documents", anchor="start")
            + _arrow(355, 231, 125, 98)
            + _label(28, 168, "preview or download", anchor="start"),
        ),
        "ai-fallback.svg": _svg(
            780,
            470,
            marker
            + _box(280, 14, 220, 46, ["AI request"])
            + _decision(390, 118, 250, 78, ["GOOGLE_API_KEY set?"])
            + _box(28, 196, 210, 58, ["Deterministic", "evidence-preserving result"])
            + _box(520, 196, 230, 58, ["Gemini primary", "with retry and backoff"])
            + _box(520, 292, 230, 46, ["Gemini fallback model"])
            + _box(520, 376, 230, 46, ["Optional Groq model"])
            + _box(28, 376, 210, 46, ["Return result"])
            + _arrow(390, 60, 390, 79)
            + _arrow(265, 118, 133, 196)
            + _label(168, 148, "no")
            + _arrow(515, 118, 635, 196)
            + _label(612, 148, "yes")
            + _arrow(635, 254, 635, 292)
            + _label(652, 278, "failure", anchor="start")
            + _arrow(635, 338, 635, 376)
            + _label(652, 362, "failure", anchor="start")
            + _arrow(520, 399, 238, 399)
            + _label(379, 384, "success or final fallback"),
        ),
        "pipeline.svg": _svg(
            860,
            248,
            marker
            + _box(28, 16, 300, 42, ["Upload or paste resume"])
            + _box(28, 74, 300, 42, ["Upload checks and security"])
            + _box(28, 132, 300, 42, ["Structured resume"])
            + _box(28, 190, 300, 42, ["Job description analysis"])
            + _box(532, 16, 300, 42, ["Baseline ATS score"])
            + _box(532, 74, 300, 42, ["Tailor, then optional AI"])
            + _box(532, 132, 300, 42, ["Claim validation and re-score"])
            + _box(532, 190, 300, 42, ["Template PDF and DOCX"])
            + _arrow(178, 58, 178, 74)
            + _arrow(178, 116, 178, 132)
            + _arrow(178, 174, 178, 190)
            + _arrow(328, 211, 430, 211)
            + f'<line x1="430" y1="211" x2="430" y2="37" stroke="{EMERALD}" stroke-width="1.6"/>'
            + _arrow(430, 37, 532, 37)
            + _label(430, 128, "then")
            + _arrow(682, 58, 682, 74)
            + _arrow(682, 116, 682, 132)
            + _arrow(682, 174, 682, 190),
        ),
        "workflow.svg": _svg(
            660,
            430,
            marker
            + _box(180, 12, 300, 40, ["Open the site"])
            + _box(180, 72, 300, 40, ["Upload or paste the resume"])
            + _box(180, 132, 300, 40, ["Paste or upload the job description"])
            + _box(180, 192, 300, 40, ["Start optimization and poll"])
            + _box(180, 252, 300, 40, ["Review score, diff, and preview"])
            + _box(24, 348, 290, 58, ["Download PDF, DOCX,", "Markdown, or TXT"])
            + _box(346, 348, 290, 58, ["Optional analyze, match,", "cover letter, interview"])
            + _arrow(330, 52, 330, 72)
            + _arrow(330, 112, 330, 132)
            + _arrow(330, 172, 330, 192)
            + _arrow(330, 232, 330, 252)
            + _arrow(260, 292, 169, 348)
            + _arrow(400, 292, 491, 348),
        ),
        "api-flow.svg": _svg(
            860,
            468,
            marker
            + _box(36, 12, 180, 42, ["Browser"])
            + _box(350, 12, 180, 42, ["FastAPI"])
            + _box(656, 12, 170, 42, ["In-memory job"])
            + f'<line x1="126" y1="54" x2="126" y2="452" stroke="{EMERALD}" stroke-width="1" stroke-dasharray="3 4"/>'
            + f'<line x1="440" y1="54" x2="440" y2="452" stroke="{EMERALD}" stroke-width="1" stroke-dasharray="3 4"/>'
            + f'<line x1="741" y1="54" x2="741" y2="250" stroke="{EMERALD}" stroke-width="1" stroke-dasharray="3 4"/>'
            + _arrow(126, 96, 440, 96)
            + _label(283, 84, "POST /api/parse")
            + _arrow(440, 128, 126, 128)
            + _label(283, 116, "resume and markdown")
            + _arrow(126, 160, 440, 160)
            + _label(283, 148, "POST /api/optimize")
            + _arrow(440, 192, 126, 192)
            + _label(283, 180, "job_id and queued")
            + _arrow(440, 224, 741, 224)
            + _label(590, 212, "run job")
            + _arrow(126, 256, 440, 256)
            + _label(283, 244, "GET /api/jobs/{job_id}")
            + _arrow(440, 288, 126, 288)
            + _label(283, 276, "status and result")
            + _arrow(126, 320, 440, 320)
            + _label(283, 308, "POST /api/preview")
            + _arrow(440, 352, 126, 352)
            + _label(283, 340, "pdf_base64 and validation")
            + _arrow(126, 384, 440, 384)
            + _label(283, 372, "POST /api/export")
            + _arrow(440, 424, 126, 424)
            + _label(283, 412, "PDF or DOCX bytes"),
        ),
        "data-flow.svg": _svg(
            880,
            150,
            marker
            + _box(12, 40, 160, 68, ["Resume and", "job description"])
            + _box(214, 40, 180, 68, ["Contact details removed", "before the model prompt"])
            + _box(436, 40, 150, 68, ["Model JSON"])
            + _box(628, 40, 236, 68, ["Claim check, then render", "with contact restored"])
            + _arrow(172, 74, 214, 74)
            + _arrow(394, 74, 436, 74)
            + _arrow(586, 74, 628, 74),
        ),
    }
    for name, content in diagrams.items():
        (DIAGRAMS / name).write_text(content, encoding="utf-8")


def slugify(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "section"


def _chapter_heading(inner: str) -> str:
    plain = html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
    match = re.match(r"^(\d+)\.\s+(.*)$", plain)
    if match:
        return f'<span class="chapter-number">{html.escape(match.group(1))}.</span> {html.escape(match.group(2))}'
    return inner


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
            inner = _chapter_heading(inner)
        return f'<h{level} id="{ident}">{inner}</h{level}>'

    body = re.sub(r"<h([1-3])>(.*?)</h\1>", add_id, body, flags=re.S)
    body = body.replace("<table>", '<table>')
    body = re.sub(r"(<table>.*?</thead>)", r"\1<tbody>", body, count=0, flags=re.S)
    # Close tbody before </table> when a thead was wrapped.
    body = body.replace("</table>", "</tbody></table>")
    body = body.replace("<tbody><tbody>", "<tbody>").replace("</tbody></tbody>", "</tbody>")
    body = body.replace("<img ", '<img class="diagram" ')
    body = re.sub(r"^.*?(?=<h2 )", "", body, count=1, flags=re.S)
    toc_items = "\n".join(
        f'<li><a href="#{ident}">{html.escape(title)}</a></li>' for ident, title in headings
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>ATS Resume Concierge Documentation</title>
  <meta name="author" content="Ramvishwajithin Porandla" />
  <style>{CSS}</style>
</head>
<body>
  <section class="cover">
    <div class="cover-bar"></div>
    <div class="cover-main">
      <div class="wordmark">ATS</div>
      <p class="eyebrow">Project documentation</p>
      <h1>ATS Resume Concierge</h1>
      <p class="subtitle">AI-Powered Resume Optimization Platform</p>
      <p class="lede">Tailors a resume to a job description and returns an explained score and downloadable documents.</p>
      <div class="cover-rule"></div>
    </div>
    <div class="meta">
      <p><span class="label">Version</span> Documentation v1.0</p>
      <p><span class="label">Date</span> 29 December 2026</p>
      <p><span class="label">Live site</span> <a href="https://ats-resume-concierge.onrender.com">https://ats-resume-concierge.onrender.com</a></p>
      <p><span class="label">Repository</span> <a href="https://github.com/RAMVISHWAJITHIN/ats-resume-concierge">https://github.com/RAMVISHWAJITHIN/ats-resume-concierge</a></p>
      <p><span class="label">Author</span> Ramvishwajithin Porandla</p>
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
        pdf_variant="pdf/ua-1",
    )
    html_path.unlink(missing_ok=True)
    print(f"Wrote {PDF}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
