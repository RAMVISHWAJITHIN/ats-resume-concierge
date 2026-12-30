"""Extract plain text from PDF, DOCX, and TXT without silently dropping content."""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from charset_normalizer import from_bytes
from docx import Document
from pypdf import PdfReader

from app.security.uploads import UploadError, ValidatedUpload

logger = logging.getLogger("ats_parser")


@dataclass
class ExtractionResult:
    text: str
    page_count: int = 1
    scanned_pdf: bool = False
    ocr_used: bool = False
    ocr_available: bool = False
    warnings: list[str] = field(default_factory=list)


def ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
        from pdf2image import convert_from_bytes  # noqa: F401
    except ImportError:
        return False
    try:
        import shutil

        return shutil.which("tesseract") is not None
    except Exception:
        return False


def _ocr_pdf(content: bytes) -> str | None:
    if not ocr_available():
        return None
    try:
        import pytesseract
        from pdf2image import convert_from_bytes

        pages = convert_from_bytes(content, dpi=200)
        texts = [pytesseract.image_to_string(page) for page in pages]
        return "\n\n".join(texts).strip()
    except Exception:
        logger.warning("OCR fallback failed")
        return None


def _clean_layout_text(text: str) -> str:
    lines: list[str] = []
    for raw in text.splitlines():
        cleaned = re.sub(r"[ \t]+", " ", raw).strip()
        if cleaned:
            lines.append(cleaned)
        elif lines and lines[-1] != "":
            lines.append("")
    return "\n".join(lines).strip()


def _extract_page_text(page: Any) -> str:
    try:
        layout = page.extract_text(extraction_mode="layout") or ""
    except Exception:
        layout = ""
    if layout.strip():
        return _clean_layout_text(layout)
    return page.extract_text() or ""


def _extract_pdf_columns(content: bytes) -> str:
    """Rebuild reading order from word positions, splitting large x-gaps."""
    import pdfplumber

    pages: list[str] = []
    name_candidate = ""
    name_size = 0.0
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        for page in pdf.pages:
            words = page.extract_words(extra_attrs=["size", "fontname"], use_text_flow=False) or []
            lines: dict[int, list[dict[str, Any]]] = {}
            for word in words:
                key = round(float(word["top"]))
                lines.setdefault(key, []).append(word)
            page_lines: list[str] = []
            page_width = float(page.width)
            for key in sorted(lines):
                row = sorted(lines[key], key=lambda item: float(item["x0"]))
                if not row:
                    continue
                size = max(float(item.get("size") or 0) for item in row)
                clusters: list[list[dict[str, Any]]] = [[row[0]]]
                for word in row[1:]:
                    gap = float(word["x0"]) - float(clusters[-1][-1]["x1"])
                    right_aligned = float(row[-1]["x1"]) >= page_width - 72
                    if gap > 18 and right_aligned:
                        clusters.append([word])
                    else:
                        clusters[-1].append(word)
                parts = [" ".join(str(item["text"]) for item in cluster).strip() for cluster in clusters]
                parts = [part for part in parts if part]
                if not parts:
                    continue
                text = parts[0] if len(parts) == 1 else " | ".join(parts)
                page_lines.append(text)
                if size > name_size and len(parts[0].split()) <= 5 and not re.search(r"[:@]", parts[0]):
                    name_candidate = parts[0]
                    name_size = size
            pages.append("\n".join(page_lines))
    text = "\n\n".join(pages).strip()
    if name_candidate and not text.startswith(name_candidate):
        text = name_candidate + "\n" + text
    return text


def extract_pdf(content: bytes) -> ExtractionResult:
    warnings: list[str] = []
    try:
        reader = PdfReader(io.BytesIO(content))
    except Exception as exc:
        raise UploadError("The PDF could not be read. It may be malformed or encrypted.") from exc

    if getattr(reader, "is_encrypted", False):
        try:
            reader.decrypt("")
        except Exception as exc:
            raise UploadError("Encrypted PDFs are not supported. Please upload an unlocked file.") from exc

    pages: list[str] = []
    try:
        text = _extract_pdf_columns(content)
    except Exception:
        text = ""
        warnings.append("Column-aware PDF extraction failed; a plain text fallback was used.")
    if not text:
        for index, page in enumerate(reader.pages, start=1):
            try:
                page_text = _extract_page_text(page)
            except Exception:
                page_text = ""
                warnings.append(f"Page {index} could not be fully extracted.")
            pages.append(page_text)
        text = "\n\n".join(pages).strip()
    scanned = len(text) < 40
    ocr_used = False
    available = ocr_available()

    if scanned:
        warnings.append(
            "This PDF appears to be scanned or image-only. Little selectable text was found."
        )
        ocr_text = _ocr_pdf(content)
        if ocr_text:
            text = ocr_text
            ocr_used = True
            scanned = False
            warnings.append("OCR fallback recovered text from the scanned PDF.")
        elif not available:
            warnings.append(
                "OCR is not available in this deployment. Paste the resume text or upload a text-based PDF or DOCX."
            )

    if not text:
        raise UploadError(
            "No text could be extracted from this PDF. "
            + (
                "OCR is unavailable here, so please paste the resume text."
                if not available
                else "Try a text-based PDF, DOCX, or pasted text."
            )
        )

    return ExtractionResult(
        text=text,
        page_count=len(reader.pages),
        scanned_pdf=scanned and not ocr_used,
        ocr_used=ocr_used,
        ocr_available=available,
        warnings=warnings,
    )


def extract_docx(content: bytes) -> ExtractionResult:
    try:
        document = Document(io.BytesIO(content))
    except Exception as exc:
        raise UploadError("The DOCX file could not be read. It may be malformed.") from exc

    blocks: list[str] = []
    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            blocks.append(paragraph.text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                blocks.append(" | ".join(cells))
    text = "\n".join(blocks).strip()
    if not text:
        raise UploadError("The DOCX file did not contain readable text.")
    return ExtractionResult(text=text, page_count=1)


def extract_txt(content: bytes) -> ExtractionResult:
    result = from_bytes(content).best()
    if result is None:
        text = content.decode("utf-8", errors="replace")
    else:
        text = str(result)
    text = text.replace("\x00", "").strip()
    if not text:
        raise UploadError("The text file is empty.")
    return ExtractionResult(text=text, page_count=1)


def extract_upload(upload: ValidatedUpload) -> ExtractionResult:
    if upload.detected_type == "pdf":
        return extract_pdf(upload.content)
    if upload.detected_type == "docx":
        return extract_docx(upload.content)
    return extract_txt(upload.content)
