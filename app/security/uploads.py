"""Secure upload validation: size, extension, MIME, and magic bytes."""

from __future__ import annotations

from dataclasses import dataclass

from app.config import get_settings

PDF_MAGIC = b"%PDF"
ZIP_MAGIC = b"PK\x03\x04"  # DOCX is a zip container
OLE_MAGIC = b"\xd0\xcf\x11\xe0"  # legacy .doc

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
ALLOWED_MIME = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
    "application/octet-stream",
}


class UploadError(ValueError):
    """Raised when an upload fails security or format checks."""


@dataclass
class ValidatedUpload:
    filename: str
    extension: str
    content: bytes
    detected_type: str


def _extension(filename: str) -> str:
    name = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if "." not in name:
        return ""
    return "." + name.rsplit(".", 1)[-1].lower()


def detect_type(content: bytes, extension: str) -> str:
    if content.startswith(PDF_MAGIC):
        return "pdf"
    if content.startswith(ZIP_MAGIC) and extension == ".docx":
        return "docx"
    if content.startswith(OLE_MAGIC):
        raise UploadError("Legacy .doc files are not supported. Please upload PDF, DOCX, or TXT.")
    if extension in {".txt", ".md"}:
        return "txt"
    # Reject binary that is not PDF/DOCX
    if b"\x00" in content[:1024]:
        raise UploadError("The uploaded file looks binary or corrupted.")
    if extension == ".pdf":
        raise UploadError("The file extension is PDF but the contents are not a valid PDF.")
    if extension == ".docx":
        raise UploadError("The file extension is DOCX but the contents are not a valid DOCX.")
    raise UploadError("Unsupported file type. Upload a PDF, DOCX, or TXT file.")


def validate_upload(
    filename: str,
    content: bytes,
    content_type: str | None = None,
) -> ValidatedUpload:
    settings = get_settings()
    if not filename or not filename.strip():
        raise UploadError("A filename is required.")
    if len(content) == 0:
        raise UploadError("The uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise UploadError(
            f"File exceeds the {settings.max_upload_bytes // (1024 * 1024)} MB upload limit."
        )
    extension = _extension(filename)
    if extension not in ALLOWED_EXTENSIONS:
        raise UploadError("Unsupported file type. Upload a PDF, DOCX, or TXT file.")
    if content_type and content_type.split(";")[0].strip().lower() not in ALLOWED_MIME:
        raise UploadError("The file MIME type is not allowed.")
    detected = detect_type(content, extension)
    if detected == "pdf" and extension != ".pdf":
        raise UploadError("File contents are PDF but the extension does not match.")
    if detected == "docx" and extension != ".docx":
        raise UploadError("File contents are DOCX but the extension does not match.")
    # Reject PDF with embedded JavaScript / launch actions
    if detected == "pdf":
        lowered = content[: min(len(content), 2_000_000)].lower()
        if b"/javascript" in lowered or b"/js " in lowered or b"/launch" in lowered:
            raise UploadError("This PDF contains active content and was rejected.")
    return ValidatedUpload(
        filename=filename.rsplit("/", 1)[-1],
        extension=extension,
        content=content,
        detected_type=detected,
    )
