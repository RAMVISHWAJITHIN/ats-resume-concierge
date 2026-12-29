"""python-docx renderer that consumes the same layout plan as the PDF path."""

from __future__ import annotations

import io
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.generation.layout import (
    LINK_COLOR,
    RULE_COLOR,
    TEXT_COLOR,
    CoverScale,
    FitTier,
    content_width,
    page_size,
)
from app.generation.metrics import decide_entry_row
from app.generation.model import Block, LayoutPlan, Run
from app.generation.templates import get_template

TWIPS = 20  # 1 pt = 20 twips


def _rgb(value: str) -> RGBColor:
    value = value.lstrip("#")
    return RGBColor(int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _set_run_font(run: Any, family: str, size: float, *, bold: bool, italic: bool, color: str) -> None:
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    run.font.color.rgb = _rgb(color)
    run.font.name = family
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), family)


def _disable_autofit_spacing(paragraph: Paragraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    spacing = ppr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        ppr.append(spacing)
    spacing.set(qn("w:beforeAutospacing"), "0")
    spacing.set(qn("w:afterAutospacing"), "0")
    widow = ppr.find(qn("w:widowControl"))
    if widow is None:
        widow = OxmlElement("w:widowControl")
        ppr.append(widow)
    widow.set(qn("w:val"), "1")


def _format_paragraph(
    paragraph: Paragraph,
    *,
    size: float,
    leading: float,
    align: str = "left",
    before: float = 0,
    after: float = 0,
    keep_next: bool = False,
    keep_together: bool = True,
    left_indent: float = 0,
    first_indent: float = 0,
) -> None:
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    fmt.line_spacing = Pt(leading)
    fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    fmt.keep_together = keep_together
    fmt.keep_with_next = keep_next
    fmt.widow_control = True
    fmt.left_indent = Pt(left_indent)
    fmt.first_line_indent = Pt(first_indent)
    paragraph.alignment = {
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "left": WD_ALIGN_PARAGRAPH.LEFT,
    }[align]
    _disable_autofit_spacing(paragraph)


def _add_hyperlink(paragraph: Paragraph, text: str, url: str, family: str, size: float, bold: bool, italic: bool) -> None:
    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    new_run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    rfonts = OxmlElement("w:rFonts")
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), family)
    rpr.append(rfonts)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(size * 2)))
    rpr.append(sz)
    szcs = OxmlElement("w:szCs")
    szcs.set(qn("w:val"), str(int(size * 2)))
    rpr.append(szcs)
    color = OxmlElement("w:color")
    color.set(qn("w:val"), LINK_COLOR.lstrip("#"))
    rpr.append(color)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    rpr.append(underline)
    if bold:
        rpr.append(OxmlElement("w:b"))
    if italic:
        rpr.append(OxmlElement("w:i"))
    new_run.append(rpr)
    text_elem = OxmlElement("w:t")
    text_elem.set(qn("xml:space"), "preserve")
    text_elem.text = text
    new_run.append(text_elem)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def _add_runs(paragraph: Paragraph, runs: list[Run], family: str, size: float, color: str, bold: bool = False, italic: bool = False) -> None:
    for item in runs:
        if item.link:
            _add_hyperlink(paragraph, item.text, item.link, family, size, bold or item.bold, italic or item.italic)
        else:
            run = paragraph.add_run(item.text)
            _set_run_font(
                run,
                family,
                size,
                bold=bold or item.bold,
                italic=italic or item.italic,
                color=color,
            )


def _add_bottom_border(paragraph: Paragraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = OxmlElement("w:pBdr")
        ppr.append(pbdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "4")
    bottom.set(qn("w:space"), "0")
    bottom.set(qn("w:color"), RULE_COLOR.lstrip("#"))
    pbdr.append(bottom)


def _set_cell_borderless(cell: Any) -> None:
    tc = cell._tc
    tcpr = tc.get_or_add_tcPr()
    tcmar = OxmlElement("w:tcMar")
    for edge in ("top", "left", "bottom", "right"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:w"), "0")
        node.set(qn("w:type"), "dxa")
        tcmar.append(node)
    tcpr.append(tcmar)
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:val"), "nil")
        borders.append(node)
    tcpr.append(borders)


def _shade_none(table: Table) -> None:
    tbl = table._tbl
    tblpr = tbl.tblPr if tbl.tblPr is not None else OxmlElement("w:tblPr")
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblpr.append(layout)
    width = OxmlElement("w:tblW")
    width.set(qn("w:type"), "dxa")
    tblpr.append(width)
    indent = OxmlElement("w:tblInd")
    indent.set(qn("w:w"), "0")
    indent.set(qn("w:type"), "dxa")
    tblpr.append(indent)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:val"), "nil")
        borders.append(node)
    tblpr.append(borders)


def _prevent_row_split(row: Any) -> None:
    tr = row._tr
    trpr = tr.get_or_add_trPr()
    cant = OxmlElement("w:cantSplit")
    trpr.append(cant)


def _add_page_footer(section: Any, family: str) -> None:
    footer = section.footer
    footer.is_linked_to_previous = False
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _format_paragraph(paragraph, size=9, leading=11, align="center")
    run1 = paragraph.add_run("Page ")
    _set_run_font(run1, family, 9, bold=False, italic=False, color=TEXT_COLOR)
    _add_field(paragraph, "PAGE", family)
    run2 = paragraph.add_run(" of ")
    _set_run_font(run2, family, 9, bold=False, italic=False, color=TEXT_COLOR)
    _add_field(paragraph, "NUMPAGES", family)
    section.footer_distance = Pt(18)


def _add_field(paragraph: Paragraph, instr: str, family: str) -> None:
    run = paragraph.add_run()
    _set_run_font(run, family, 9, bold=False, italic=False, color=TEXT_COLOR)
    r = run._r
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = f" {instr} "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r.append(fld_begin)
    r2 = paragraph.add_run()._r
    r2.append(instr_text)
    r3 = paragraph.add_run()._r
    r3.append(fld_end)


def _configure_document(document: Any, family: str, page: str, margin_x: float, margin_y: float) -> None:
    section = document.sections[0]
    width, height = page_size(page)
    section.page_width = Pt(width)
    section.page_height = Pt(height)
    section.left_margin = Pt(margin_x)
    section.right_margin = Pt(margin_x)
    section.top_margin = Pt(margin_y)
    section.bottom_margin = Pt(margin_y)
    normal = document.styles["Normal"]
    normal.font.name = family
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = _rgb(TEXT_COLOR)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), family)
    # Disable document hyphenation.
    settings = document.settings.element
    hyphen = settings.find(qn("w:autoHyphenation"))
    if hyphen is None:
        hyphen = OxmlElement("w:autoHyphenation")
        settings.append(hyphen)
    hyphen.set(qn("w:val"), "0")


def _entry_paragraph(
    document: Any,
    block: Block,
    family: str,
    size: float,
    leading: float,
    right_size: float,
    width: float,
    color: str,
    bold: bool,
    italic: bool,
) -> None:
    decision = decide_entry_row(block.runs, block.right, family, size, right_size, width)
    mode = str(decision["mode"])
    if mode in {"left_only", "single"}:
        paragraph = document.add_paragraph()
        _format_paragraph(
            paragraph,
            size=size,
            leading=leading,
            before=block.space_before,
            after=block.space_after,
            keep_next=block.keep_with_next,
        )
        if block.right:
            paragraph.paragraph_format.tab_stops.add_tab_stop(Pt(width), WD_TAB_ALIGNMENT.RIGHT)
        _add_runs(paragraph, block.runs, family, size, color, bold=bold, italic=italic)
        if block.right:
            tab = paragraph.add_run("\t")
            _set_run_font(tab, family, size, bold=False, italic=False, color=color)
            _add_runs(
                paragraph,
                block.right,
                family,
                right_size,
                color,
                bold=bold,
                italic=italic,
            )
        return
    if mode == "stacked":
        paragraph = document.add_paragraph()
        _format_paragraph(paragraph, size=size, leading=leading, keep_next=True)
        _add_runs(paragraph, block.runs, family, size, color, bold=bold, italic=italic)
        right = document.add_paragraph()
        _format_paragraph(
            right,
            size=right_size,
            leading=leading,
            align="right",
            after=block.space_after,
            keep_next=block.keep_with_next,
        )
        _add_runs(right, block.right, family, right_size, color, bold=bold, italic=italic)
        return
    # Wrapped: borderless two-column table.
    right_width = max(36.0, float(decision["right_width"]) + 2.0)
    left_width = width - right_width
    table = document.add_table(rows=1, cols=2)
    _shade_none(table)
    table.autofit = False
    table.columns[0].width = Pt(left_width)
    table.columns[1].width = Pt(right_width)
    row = table.rows[0]
    _prevent_row_split(row)
    left_cell, right_cell = row.cells
    _set_cell_borderless(left_cell)
    _set_cell_borderless(right_cell)
    # 12 pt gap between columns via left-cell right margin.
    tcpr = left_cell._tc.get_or_add_tcPr()
    tcmar = tcpr.find(qn("w:tcMar"))
    if tcmar is not None:
        right_mar = tcmar.find(qn("w:right"))
        if right_mar is not None:
            right_mar.set(qn("w:w"), str(int(12 * TWIPS)))
    left_p = left_cell.paragraphs[0]
    _format_paragraph(left_p, size=size, leading=leading, keep_next=block.keep_with_next)
    _add_runs(left_p, block.runs, family, size, color, bold=bold, italic=italic)
    right_p = right_cell.paragraphs[0]
    _format_paragraph(right_p, size=right_size, leading=leading, align="right")
    _add_runs(right_p, block.right, family, right_size, color, bold=bold, italic=italic)
    if block.space_after:
        spacer = document.add_paragraph()
        _format_paragraph(spacer, size=size, leading=block.space_after, after=0)


def render_docx(
    plan: LayoutPlan,
    template_id: str,
    *,
    tier: FitTier | None = None,
    cover: CoverScale | None = None,
    multipage: bool = False,
) -> bytes:
    template = get_template(template_id)
    family = template["family"]
    color = template["accent"] if plan.kind == "resume" else TEXT_COLOR
    document = Document()
    if cover is not None:
        margin_x, margin_y = cover.margin_x, cover.margin_y
        width = page_size(plan.page_size)[0] - 2 * margin_x
    else:
        assert tier is not None
        margin_x = margin_y = tier.margin
        width = content_width(plan.page_size, tier.margin)
    _configure_document(document, family, plan.page_size, margin_x, margin_y)
    scale = tier.type if tier else None

    def paragraph() -> Paragraph:
        return document.add_paragraph()

    for block in plan.blocks:
        if block.kind == "heading" and scale is not None:
            p = paragraph()
            _format_paragraph(
                p,
                size=scale.heading,
                leading=scale.heading_leading,
                before=block.space_before,
                after=block.space_after,
                keep_next=True,
            )
            _add_bottom_border(p)
            _add_runs(p, block.runs, family, scale.heading, color, bold=True)
            continue
        if block.kind in {"primary", "secondary"} and scale is not None:
            size = scale.primary if block.kind == "primary" else scale.secondary
            leading = scale.primary_leading if block.kind == "primary" else scale.secondary_leading
            _entry_paragraph(
                document,
                block,
                family,
                size,
                leading,
                scale.date,
                width,
                TEXT_COLOR,
                bold=block.kind == "primary",
                italic=block.kind == "secondary",
            )
            continue
        if block.kind == "bullet" and scale is not None:
            p = paragraph()
            _format_paragraph(
                p,
                size=scale.body,
                leading=scale.body_leading,
                after=block.space_after,
                left_indent=24,
                first_indent=-12,
                keep_together=True,
            )
            p.paragraph_format.tab_stops.add_tab_stop(Pt(24), WD_TAB_ALIGNMENT.LEFT)
            bullet = p.add_run("•")
            _set_run_font(bullet, family, scale.body, bold=False, italic=False, color=TEXT_COLOR)
            tab = p.add_run("\t")
            _set_run_font(tab, family, scale.body, bold=False, italic=False, color=TEXT_COLOR)
            _add_runs(p, block.runs, family, scale.body, TEXT_COLOR)
            continue
        # Header, body, skills, cover lines.
        if cover is not None:
            size = {
                "name": cover.name,
                "location": cover.location,
                "contact": cover.contact,
            }.get(block.kind, cover.body)
            leading = {
                "name": cover.name_leading,
                "location": 13.0,
                "contact": 13.0,
            }.get(block.kind, cover.leading)
        elif scale is not None:
            size = {
                "name": scale.name,
                "location": scale.location,
                "contact": scale.contact,
                "skill": scale.body,
                "body": scale.body,
            }.get(block.kind, scale.body)
            leading = {
                "name": scale.name_leading,
                "location": scale.location_leading,
                "contact": scale.contact_leading,
                "skill": scale.body_leading,
                "body": scale.body_leading,
            }.get(block.kind, scale.body_leading)
        else:
            size, leading = 11.0, 14.5
        align = "center" if block.kind in {"name", "location", "contact"} else "left"
        p = paragraph()
        _format_paragraph(
            p,
            size=size,
            leading=leading,
            align=align,
            before=block.space_before,
            after=block.space_after,
            keep_next=block.keep_with_next,
        )
        _add_runs(
            p,
            block.runs,
            family,
            size,
            color if block.kind == "name" else TEXT_COLOR,
            bold=block.kind in {"name", "cover_signname"} or any(run.bold for run in block.runs),
            italic=block.kind == "secondary",
        )
        if block.kind == "rule":
            _add_bottom_border(p)
    if multipage:
        _add_page_footer(document.sections[0], family)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
