"""ReportLab renderer that consumes a shared layout plan."""

from __future__ import annotations

import io
from typing import Any

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageTemplate,
    Paragraph,
    Spacer,
)
from reportlab.platypus.flowables import Flowable

from app.generation.fonts import face_name, register_fonts, split_font_runs
from app.generation.layout import (
    FOOTER_FROM_BOTTOM,
    FOOTER_SIZE,
    LINK_COLOR,
    RULE_COLOR,
    TEXT_COLOR,
    CoverScale,
    FitTier,
    content_width,
    page_size,
)
from app.generation.metrics import decide_entry_row, wrap_runs
from app.generation.model import LayoutPlan, Run
from app.generation.templates import get_template


def _color(value: str) -> Color:
    return HexColor(value)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _markup(runs: list[Run], family: str) -> str:
    parts: list[str] = []
    for run in runs:
        chunks = []
        for face, text in split_font_runs(run.text, family, bold=run.bold, italic=run.italic):
            piece = _escape(text)
            if face != face_name(family, bold=run.bold, italic=run.italic):
                piece = f'<font name="{face}">{piece}</font>'
            chunks.append(piece)
        inner = "".join(chunks)
        if run.bold:
            inner = f"<b>{inner}</b>"
        if run.italic:
            inner = f"<i>{inner}</i>"
        if run.link:
            inner = f'<link href="{_escape(run.link)}" color="{LINK_COLOR}"><u>{inner}</u></link>'
        parts.append(inner)
    return "".join(parts) or " "


class SectionRule(Flowable):
    def __init__(self, text: str, style: ParagraphStyle, width: float, after: float, family: str) -> None:
        super().__init__()
        self.text = text
        self.style = style
        self.rule_width = width
        self.after = after
        self.family = family
        self._para = Paragraph(text, style)

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        _w, h = self._para.wrap(availWidth, availHeight)
        self.width = availWidth
        self.height = h + 0.5 + self.after
        return availWidth, self.height

    def draw(self) -> None:
        self._para.drawOn(self.canv, 0, 0.5 + self.after)
        self.canv.setStrokeColor(_color(RULE_COLOR))
        self.canv.setLineWidth(0.5)
        y = self.after
        self.canv.line(0, y, self.rule_width, y)


class EntryRow(Flowable):
    def __init__(
        self,
        left: list[Run],
        right: list[Run],
        family: str,
        left_size: float,
        left_leading: float,
        right_size: float,
        right_leading: float,
        width: float,
        left_bold: bool,
        left_italic: bool,
        right_bold: bool,
        right_italic: bool,
    ) -> None:
        super().__init__()
        self.left = left
        self.right = right
        self.family = family
        self.left_size = left_size
        self.left_leading = left_leading
        self.right_size = right_size
        self.right_leading = right_leading
        self.box_width = width
        self.left_bold = left_bold
        self.left_italic = left_italic
        self.right_bold = right_bold
        self.right_italic = right_italic
        self.decision: dict[str, Any] = {}
        self.left_lines: list[list[Run]] = []
        self.right_lines: list[list[Run]] = []

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        width = min(availWidth, self.box_width)
        self.decision = decide_entry_row(
            self.left, self.right, self.family, self.left_size, self.right_size, width
        )
        mode = str(self.decision["mode"])
        left_width = float(self.decision["left_width"])
        self.left_lines = wrap_runs(self.left, self.family, self.left_size, left_width) if self.left else []
        if mode == "stacked" and self.right:
            self.right_lines = wrap_runs(self.right, self.family, self.right_size, width)
        else:
            self.right_lines = [self.right] if self.right else []
        left_h = max(1, len(self.left_lines)) * self.left_leading
        if mode == "stacked":
            self.height = left_h + (len(self.right_lines) * self.right_leading)
        else:
            self.height = max(left_h, self.right_leading if self.right else 0)
        self.width = width
        return self.width, self.height

    def _draw_runs(self, runs: list[Run], x: float, y: float, size: float, bold: bool, italic: bool) -> float:
        cursor = x
        for run in runs:
            face_bold = bold or run.bold
            face_italic = italic or run.italic
            for face, text in split_font_runs(run.text, self.family, bold=face_bold, italic=face_italic):
                self.canv.setFont(face, size)
                if run.link:
                    self.canv.setFillColor(_color(LINK_COLOR))
                else:
                    self.canv.setFillColor(_color(TEXT_COLOR))
                self.canv.drawString(cursor, y, text)
                text_width = self.canv.stringWidth(text, face, size)
                if run.link:
                    self.canv.setStrokeColor(_color(LINK_COLOR))
                    self.canv.setLineWidth(0.4)
                    self.canv.line(cursor, y - 1.0, cursor + text_width, y - 1.0)
                    self.canv.linkURL(run.link, (cursor, y - 2, cursor + text_width, y + size), relative=1)
                cursor += text_width
        return cursor

    def draw(self) -> None:
        mode = str(self.decision.get("mode") or "left_only")
        for index, line in enumerate(self.left_lines):
            baseline = self.height - ((index + 1) * self.left_leading) + (self.left_leading - self.left_size)
            self._draw_runs(line, 0, baseline, self.left_size, self.left_bold, self.left_italic)
        if not self.right:
            return
        if mode == "stacked":
            top = self.height - (len(self.left_lines) * self.left_leading)
            for index, line in enumerate(self.right_lines):
                baseline = top - ((index + 1) * self.right_leading) + (self.right_leading - self.right_size)
                text_width = 0.0
                from app.generation.metrics import runs_width

                text_width = runs_width(line, self.family, self.right_size)
                self._draw_runs(
                    line,
                    self.width - text_width,
                    baseline,
                    self.right_size,
                    self.right_bold,
                    self.right_italic,
                )
            return
        from app.generation.metrics import runs_width

        text_width = runs_width(self.right, self.family, self.right_size)
        baseline = self.height - self.left_leading + (self.left_leading - self.left_size)
        self._draw_runs(
            self.right,
            self.width - text_width,
            baseline,
            self.right_size,
            self.right_bold,
            self.right_italic,
        )


class NumberedCanvas(pdfcanvas.Canvas):
    def __init__(self, *args: Any, family: str = "Liberation Serif", pagesize: tuple[float, float] | None = None, **kwargs: Any) -> None:
        super().__init__(*args, pagesize=pagesize, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._family = family
        self._page_size = pagesize or (612.0, 792.0)
        register_fonts()
        self.setFont(face_name(family), 10)

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        page_count = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            if page_count > 1:
                self._draw_footer(page_count)
            super().showPage()
        super().save()

    def _draw_footer(self, page_count: int) -> None:
        label = f"Page {self._pageNumber} of {page_count}"
        self.setFont(face_name(self._family), FOOTER_SIZE)
        self.setFillColor(_color(TEXT_COLOR))
        width, _ = self._page_size
        self.drawCentredString(width / 2.0, FOOTER_FROM_BOTTOM, label)


def _styles(family: str, tier: FitTier | None, cover: CoverScale | None, accent: str) -> dict[str, ParagraphStyle]:
    text = _color(TEXT_COLOR)
    if cover is not None:
        return {
            "name": ParagraphStyle(
                "CoverName",
                fontName=face_name(family, bold=True),
                fontSize=cover.name,
                leading=cover.name_leading,
                alignment=TA_CENTER,
                textColor=text,
                spaceBefore=0,
                spaceAfter=0,
            ),
            "location": ParagraphStyle(
                "CoverLocation",
                fontName=face_name(family),
                fontSize=cover.location,
                leading=13,
                alignment=TA_CENTER,
                textColor=text,
            ),
            "contact": ParagraphStyle(
                "CoverContact",
                fontName=face_name(family),
                fontSize=cover.contact,
                leading=13,
                alignment=TA_CENTER,
                textColor=text,
            ),
            "body": ParagraphStyle(
                "CoverBody",
                fontName=face_name(family),
                fontSize=cover.body,
                leading=cover.leading,
                alignment=TA_LEFT,
                textColor=text,
                firstLineIndent=0,
            ),
        }
    assert tier is not None
    scale = tier.type
    return {
        "name": ParagraphStyle(
            "ResumeName",
            fontName=face_name(family, bold=True),
            fontSize=scale.name,
            leading=scale.name_leading,
            alignment=TA_CENTER,
            textColor=_color(accent),
        ),
        "location": ParagraphStyle(
            "ResumeLocation",
            fontName=face_name(family),
            fontSize=scale.location,
            leading=scale.location_leading,
            alignment=TA_CENTER,
            textColor=text,
        ),
        "contact": ParagraphStyle(
            "ResumeContact",
            fontName=face_name(family),
            fontSize=scale.contact,
            leading=scale.contact_leading,
            alignment=TA_CENTER,
            textColor=text,
        ),
        "heading": ParagraphStyle(
            "ResumeSection",
            fontName=face_name(family, bold=True),
            fontSize=scale.heading,
            leading=scale.heading_leading,
            alignment=TA_LEFT,
            textColor=_color(accent),
        ),
        "body": ParagraphStyle(
            "ResumeBody",
            fontName=face_name(family),
            fontSize=scale.body,
            leading=scale.body_leading,
            alignment=TA_LEFT,
            textColor=text,
        ),
        "bullet": ParagraphStyle(
            "ResumeBullet",
            fontName=face_name(family),
            fontSize=scale.body,
            leading=scale.body_leading,
            alignment=TA_LEFT,
            leftIndent=24,
            bulletIndent=12,
            bulletFontName=face_name(family),
            bulletFontSize=scale.body,
            textColor=text,
        ),
        "skill": ParagraphStyle(
            "ResumeSkill",
            fontName=face_name(family),
            fontSize=scale.body,
            leading=scale.body_leading,
            alignment=TA_LEFT,
            textColor=text,
        ),
    }


def _flowables(
    plan: LayoutPlan,
    family: str,
    styles: dict[str, ParagraphStyle],
    width: float,
    tier: FitTier | None,
    cover: CoverScale | None,
) -> list[Any]:
    story: list[Any] = []
    pending: list[Any] = []

    def flush_pending() -> None:
        nonlocal pending
        if pending:
            story.append(KeepTogether(pending) if len(pending) > 1 else pending[0])
            pending = []

    scale = tier.type if tier else None
    for block in plan.blocks:
        items: list[Any] = []
        if block.space_before:
            items.append(Spacer(1, block.space_before))
        if block.kind == "heading":
            items.append(
                SectionRule(
                    _markup(block.runs, family),
                    styles["heading"],
                    width,
                    block.space_after,
                    family,
                )
            )
        elif block.kind in {"primary", "secondary"} and scale is not None:
            left_size = scale.primary if block.kind == "primary" else scale.secondary
            left_leading = scale.primary_leading if block.kind == "primary" else scale.secondary_leading
            right_size = scale.date
            items.append(
                EntryRow(
                    block.runs,
                    block.right,
                    family,
                    left_size,
                    left_leading,
                    right_size,
                    left_leading,
                    width,
                    left_bold=block.kind == "primary",
                    left_italic=block.kind == "secondary",
                    right_bold=block.kind == "primary",
                    right_italic=block.kind == "secondary",
                )
            )
        elif block.kind == "bullet":
            items.append(Paragraph(_markup(block.runs, family), styles["bullet"], bulletText="•"))
        elif block.kind == "rule":
            items.append(Spacer(1, 4))
            items.append(SectionRule("", styles.get("body") or styles["contact"], width, 12, family))
        elif block.kind in styles:
            items.append(Paragraph(_markup(block.runs, family), styles[block.kind if block.kind in styles else "body"]))
        else:
            style = styles.get("body") or styles["contact"]
            items.append(Paragraph(_markup(block.runs, family), style))
        if block.space_after and block.kind != "heading":
            items.append(Spacer(1, block.space_after))
        if block.keep_with_next:
            pending.extend(items)
        else:
            if pending:
                pending.extend(items)
                flush_pending()
            else:
                story.extend(items)
    flush_pending()
    return story


def render_pdf(
    plan: LayoutPlan,
    template_id: str,
    *,
    tier: FitTier | None = None,
    cover: CoverScale | None = None,
    margin: float | None = None,
    margin_x: float | None = None,
    margin_y: float | None = None,
) -> bytes:
    register_fonts()
    template = get_template(template_id)
    family = template["family"]
    pagesize = page_size(plan.page_size)
    if cover is not None:
        left = right = cover.margin_x
        top = bottom = cover.margin_y
        width = pagesize[0] - left - right
    else:
        assert tier is not None
        inset = margin if margin is not None else tier.margin
        left = right = top = bottom = inset
        width = content_width(plan.page_size, inset)
    if margin_x is not None:
        left = right = margin_x
        width = pagesize[0] - left - right
    if margin_y is not None:
        top = bottom = margin_y
    styles = _styles(family, tier, cover, template["accent"])
    buffer = io.BytesIO()
    doc = BaseDocTemplate(
        buffer,
        pagesize=pagesize,
        title=plan.title,
        leftMargin=left,
        rightMargin=right,
        topMargin=top,
        bottomMargin=bottom,
    )
    frame = Frame(
        left,
        bottom,
        width,
        pagesize[1] - top - bottom,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="main",
    )
    doc.addPageTemplates([PageTemplate(id="main", frames=[frame])])
    story = _flowables(plan, family, styles, width, tier, cover)
    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: NumberedCanvas(*args, family=family, **kwargs),
    )
    return _drop_unused_helvetica(buffer.getvalue())


def _drop_unused_helvetica(pdf_bytes: bytes) -> bytes:
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject

    reader = PdfReader(io.BytesIO(pdf_bytes))
    writer = PdfWriter()
    writer.append(reader)
    for page in writer.pages:
        content = page.get_contents()
        raw = content.get_data() if content is not None else b""
        resources = page.get("/Resources")
        if resources is None:
            continue
        fonts = resources.get("/Font")
        if fonts is None:
            continue
        fonts = fonts.get_object()
        replacement = None
        helvetica_names = []
        for name, font in list(fonts.items()):
            resolved = font.get_object() if hasattr(font, "get_object") else font
            base = str(resolved.get("/BaseFont") or "")
            if "Helvetica" in base:
                helvetica_names.append(str(name))
            elif replacement is None and "Liberation" in base:
                replacement = str(name)
        text = raw.decode("latin1", errors="ignore")
        if replacement:
            for name in helvetica_names:
                text = text.replace(f"{name} ", f"{replacement} ")
            from pypdf.generic import DecodedStreamObject

            new_content = DecodedStreamObject()
            new_content.set_data(text.encode("latin1", errors="ignore"))
            page[NameObject("/Contents")] = new_content
        for name in helvetica_names:
            key = NameObject(name)
            if key in fonts:
                del fonts[key]
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()
