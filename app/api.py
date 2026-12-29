"""Public FastAPI application. No accounts, no API keys in the browser."""

from __future__ import annotations

import asyncio
import base64
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from app.analysis.jd_analyzer import analyze_job_description
from app.config import get_settings
from app.features.career import (
    analyze_resume_only,
    enhance_bullets_with_model,
    generate_cover_letter,
    generate_summary,
    interview_prep,
    linkedin_optimize,
    match_jobs,
    resume_chat,
    skills_gap,
)
from app.generation.documents import (
    generate_cover_letter_docx,
    generate_cover_letter_pdf,
    generate_docx,
    generate_pdf,
    markdown_to_plain,
    preview_cover_letter,
    preview_resume,
)
from app.generation.previews import sample_pdf, sample_png
from app.generation.templates import TEMPLATES, list_templates
from app.parsing.resume_parser import resume_to_markdown
from app.pipeline.jobs import jobs
from app.pipeline.orchestrator import (
    optimize_resume,
    parse_jd_upload,
    parse_resume_bytes,
    parse_text_document,
)
from app.pipeline.tempfiles import cleanup_temp, temp_file_count
from app.providers.base import ModelOutputError, ModelUnavailable, ProviderNotConfigured
from app.providers.chain import provider_order
from app.providers.gemini import UNAVAILABLE_NOTICE, get_provider
from app.providers.status import health_fields
from app.schemas import ResumeDocument
from app.security.guard import FRIENDLY_REJECTION, guard_resume, guard_text
from app.security.rate_limit import limiter
from app.security.uploads import UploadError

logger = logging.getLogger("ats_api")
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
_BACKGROUND_TASKS: set[asyncio.Task[None]] = set()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        settings = get_settings()
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > settings.max_request_bytes:
            return JSONResponse({"detail": "Request body is too large."}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; script-src 'self'; connect-src 'self'; "
            "frame-src 'self' blob:; object-src 'self' blob:; img-src 'self' data: blob:"
        )
        if settings.environment != "development":
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response


class TextResumeIn(BaseModel):
    text: str = Field(min_length=1)
    filename: str = "resume.txt"


class OptimizeIn(BaseModel):
    resume_text: str | None = None
    resume: dict[str, Any] | None = None
    job_description: str = Field(min_length=1)
    template_id: str = "professional_classic"


class MatchIn(BaseModel):
    resume_text: str
    job_descriptions: list[str]


class ChatIn(BaseModel):
    resume_text: str
    question: str = Field(min_length=1)


class ExportIn(BaseModel):
    resume: dict[str, Any]
    template_id: str = "professional_classic"
    format: str = "pdf"
    page_size: str = "letter"


class CoverExportIn(BaseModel):
    text: str
    name: str | None = None
    format: str = "pdf"
    resume: dict[str, Any] | None = None
    page_size: str = "letter"
    recipient_name: str | None = None
    recipient_title: str | None = None
    organization: str | None = None
    address: str | None = None
    subject: str | None = None


def _provider_or_none():
    settings = get_settings()
    if not settings.gemini_configured:
        return None
    try:
        return get_provider()
    except ProviderNotConfigured:
        return None


async def _feature_with_fallback(provider, llm_call, fallback_call) -> dict[str, Any]:
    if provider is None:
        return await fallback_call()
    try:
        result = await llm_call(provider)
        notice = getattr(provider, "last_notice", None)
        if notice and getattr(provider, "used_fallback", False):
            result["llm_notice"] = notice
        result["ai_provider"] = getattr(provider, "name", None)
        result["ai_model"] = getattr(provider, "model", None)
        return result
    except ModelOutputError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ModelUnavailable as exc:
        logger.warning(
            "Gemini model unavailable: status=%s model=%s",
            exc.status,
            exc.model,
        )
        result = await fallback_call()
        result["llm_notice"] = UNAVAILABLE_NOTICE
        result["ai_provider"] = None
        result["ai_model"] = None
        result["llm_used"] = False
        return result


def _resume_from_payload(resume_text: str | None, resume: dict[str, Any] | None) -> ResumeDocument:
    if resume:
        return guard_resume(ResumeDocument.model_validate(resume))
    if resume_text:
        return parse_text_document(resume_text)
    raise HTTPException(status_code=400, detail="Provide resume text or a parsed resume.")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ATS Resume Concierge",
        description="Free, open-source resume optimization. No accounts.",
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url=None,
    )
    origins = settings.cors_origin_list
    if not origins and not settings.cors_origin_regex.strip():
        origins = ["http://localhost:8000"]
    cors_kwargs: dict[str, Any] = {
        "allow_origins": origins,
        "allow_credentials": False,
        "allow_methods": ["GET", "POST", "OPTIONS"],
        "allow_headers": ["Content-Type"],
    }
    if settings.cors_origin_regex.strip():
        cors_kwargs["allow_origin_regex"] = settings.cors_origin_regex.strip()
    app.add_middleware(CORSMiddleware, **cors_kwargs)
    app.add_middleware(SecurityHeadersMiddleware)

    @app.exception_handler(PermissionError)
    async def permission_error_handler(request: Request, exc: PermissionError) -> JSONResponse:
        return JSONResponse({"detail": FRIENDLY_REJECTION}, status_code=400)

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        cleanup_temp()
        return {
            "status": "ok",
            "service": "ats-resume-concierge",
            "gemini_configured": settings.gemini_configured,
            "gemini_model": settings.model,
            "gemini_fallback_model": settings.gemini_fallback_model or "gemini-flash-lite-latest",
            "groq_configured": settings.groq_configured,
            "groq_model": settings.groq_model if settings.groq_configured else None,
            "providers": provider_order(),
            "ocr_available": __import__("app.parsing.extract", fromlist=["ocr_available"]).ocr_available(),
            "temp_files": temp_file_count(),
            **health_fields(),
        }

    @app.get("/api/meta")
    async def meta() -> dict[str, Any]:
        return {
            "name": "ATS Resume Concierge",
            "tagline": "Your next opportunity starts with a better resume.",
            "mission": "Making professional, AI-powered resume assistance accessible to everyone.",
            "gemini_configured": settings.gemini_configured,
            "gemini_model": settings.model,
            "gemini_fallback_model": settings.gemini_fallback_model or None,
            "templates": list_templates(),
            "privacy": {
                "accounts": False,
                "stores_resumes_by_default": False,
                "sends_documents_to_gemini": settings.gemini_configured,
                "local_ai_mode": False,
            },
        }

    @app.get("/api/templates")
    async def templates() -> dict[str, Any]:
        return {"templates": list_templates()}

    @app.get("/api/templates/{template_id}/preview.png")
    async def template_preview_png(request: Request, template_id: str) -> Response:
        limiter.check(request)
        if template_id not in TEMPLATES:
            raise HTTPException(status_code=404, detail="Unknown template.")
        try:
            data = sample_png(template_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail="Template preview is unavailable.") from exc
        return Response(
            data,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @app.get("/api/templates/{template_id}/sample.pdf")
    async def template_sample_pdf(request: Request, template_id: str) -> Response:
        limiter.check(request)
        if template_id not in TEMPLATES:
            raise HTTPException(status_code=404, detail="Unknown template.")
        data = sample_pdf(template_id)
        return Response(
            data,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename={template_id}-sample.pdf",
                "Cache-Control": "public, max-age=3600",
            },
        )

    @app.post("/api/parse")
    async def parse_resume(
        request: Request,
        file: UploadFile | None = File(default=None),
        text: str | None = Form(default=None),
    ) -> dict[str, Any]:
        limiter.check(request)
        try:
            if file is not None:
                content = await file.read()
                resume = parse_resume_bytes(file.filename or "resume.txt", content, file.content_type)
            elif text:
                resume = parse_text_document(text)
            else:
                raise HTTPException(status_code=400, detail="Upload a resume file or paste resume text.")
        except PermissionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except (UploadError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"resume": resume.model_dump(), "markdown": resume_to_markdown(resume)}

    @app.post("/api/parse-jd")
    async def parse_jd(
        request: Request,
        file: UploadFile | None = File(default=None),
        text: str | None = Form(default=None),
    ) -> dict[str, Any]:
        limiter.check(request)
        try:
            if file is not None:
                content = await file.read()
                jd_text = parse_jd_upload(file.filename or "jd.txt", content, file.content_type)
            elif text:
                jd_text = text
            else:
                raise HTTPException(status_code=400, detail="Paste a job description or upload a document.")
            jd_text = guard_text(jd_text)
        except (UploadError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = analyze_job_description(jd_text)
        return {"text": jd_text, "analysis": analysis.model_dump()}

    @app.post("/api/analyze")
    async def analyze(request: Request, payload: TextResumeIn) -> dict[str, Any]:
        limiter.check(request)
        resume = parse_text_document(guard_text(payload.text), payload.filename)
        return analyze_resume_only(resume)

    @app.post("/api/score")
    async def score(request: Request, payload: OptimizeIn) -> dict[str, Any]:
        limiter.check(request)
        resume = _resume_from_payload(payload.resume_text, payload.resume)
        jd_text = guard_text(payload.job_description)
        from app.scoring.ats import score_document

        result = score_document(resume, jd_text)
        return result.model_dump()

    async def _run_optimize(job_id: str, resume: ResumeDocument, jd: str, template_id: str) -> None:
        try:
            jobs.update(job_id, status="running", stage="start", percent=4, message="Starting optimization")
            result = await optimize_resume(
                resume=resume,
                jd_text=jd,
                provider=_provider_or_none(),
                template_id=template_id,
                job_id=job_id,
            )
            jobs.update(
                job_id,
                status="completed",
                stage="complete",
                percent=100,
                message="Optimization complete",
                result=result,
            )
        except PermissionError as exc:
            jobs.update(job_id, status="failed", stage="security", percent=100, message=str(exc), error=str(exc))
        except Exception as exc:
            logger.warning("Optimization failed: %s", type(exc).__name__)
            jobs.update(
                job_id,
                status="failed",
                stage="error",
                percent=100,
                message="Optimization failed.",
                error="Optimization failed. Please try again.",
            )

    @app.post("/api/optimize")
    async def optimize(request: Request, payload: OptimizeIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = _resume_from_payload(payload.resume_text, payload.resume)
        jd_text = guard_text(payload.job_description)
        job = jobs.create()
        task = asyncio.create_task(
            _run_optimize(job.job_id, resume, jd_text, payload.template_id)
        )
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)
        return {"job_id": job.job_id, "status": job.status}

    @app.get("/api/jobs/{job_id}")
    async def job_status(request: Request, job_id: str) -> dict[str, Any]:
        limiter.check(request, poll=True)
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found or expired.")
        return job.model_dump()

    @app.post("/api/match")
    async def match(request: Request, payload: MatchIn) -> dict[str, Any]:
        limiter.check(request)
        resume = parse_text_document(guard_text(payload.resume_text))
        descriptions = [guard_text(item) for item in payload.job_descriptions]
        return match_jobs(resume, descriptions)

    @app.post("/api/skills-gap")
    async def gap(request: Request, payload: OptimizeIn) -> dict[str, Any]:
        limiter.check(request)
        resume = _resume_from_payload(payload.resume_text, payload.resume)
        return skills_gap(resume, guard_text(payload.job_description))

    @app.post("/api/enhance-bullets")
    async def bullets(request: Request, payload: TextResumeIn) -> dict[str, Any]:
        limiter.check(request)
        resume = parse_text_document(guard_text(payload.text), payload.filename)
        return await _feature_with_fallback(
            _provider_or_none(),
            lambda provider: enhance_bullets_with_model(resume, provider),
            lambda: enhance_bullets_with_model(resume, None),
        )

    @app.post("/api/summary")
    async def summary(request: Request, payload: TextResumeIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = parse_text_document(guard_text(payload.text), payload.filename)
        return await _feature_with_fallback(
            _provider_or_none(),
            lambda provider: generate_summary(resume, provider),
            lambda: generate_summary(resume, None),
        )

    @app.post("/api/cover-letter")
    async def cover(request: Request, payload: OptimizeIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = _resume_from_payload(payload.resume_text, payload.resume)
        return await _feature_with_fallback(
            _provider_or_none(),
            lambda provider: generate_cover_letter(resume, payload.job_description, provider),
            lambda: generate_cover_letter(resume, payload.job_description, None),
        )

    @app.post("/api/interview")
    async def interview(request: Request, payload: OptimizeIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = _resume_from_payload(payload.resume_text, payload.resume)
        return await _feature_with_fallback(
            _provider_or_none(),
            lambda provider: interview_prep(resume, payload.job_description, provider),
            lambda: interview_prep(resume, payload.job_description, None),
        )

    @app.post("/api/linkedin")
    async def linkedin(request: Request, payload: TextResumeIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = parse_text_document(guard_text(payload.text), payload.filename)
        return await _feature_with_fallback(
            _provider_or_none(),
            lambda provider: linkedin_optimize(resume, provider),
            lambda: linkedin_optimize(resume, None),
        )

    @app.post("/api/chat")
    async def chat(request: Request, payload: ChatIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = parse_text_document(guard_text(payload.resume_text))
        question = guard_text(payload.question)
        return await _feature_with_fallback(
            _provider_or_none(),
            lambda provider: resume_chat(resume, question, provider),
            lambda: resume_chat(resume, question, None),
        )

    @app.post("/api/export")
    async def export(request: Request, payload: ExportIn) -> Response:
        limiter.check(request)
        from app.pipeline.tailor import _strip_doc_placeholders
        from app.security.sanitize import sanitize_resume

        resume = sanitize_resume(_strip_doc_placeholders(ResumeDocument.model_validate(payload.resume)))
        fmt = payload.format.lower()
        page_size = payload.page_size if payload.page_size in {"letter", "a4"} else "letter"
        if fmt == "pdf":
            data = generate_pdf(resume, payload.template_id, page_size)
            return Response(data, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=resume.pdf"})
        if fmt == "docx":
            data = generate_docx(resume, payload.template_id, page_size)
            return Response(
                data,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": "attachment; filename=resume.docx"},
            )
        if fmt == "md":
            return Response(resume_to_markdown(resume), media_type="text/markdown")
        if fmt == "txt":
            return Response(markdown_to_plain(resume_to_markdown(resume)), media_type="text/plain")
        raise HTTPException(status_code=400, detail="Format must be pdf, docx, md, or txt.")

    @app.post("/api/export-cover-letter")
    async def export_cover(request: Request, payload: CoverExportIn) -> Response:
        limiter.check(request)
        from app.security.sanitize import sanitize_resume, strip_meta_text

        resume = sanitize_resume(ResumeDocument.model_validate(payload.resume)) if payload.resume else None
        text = guard_text(payload.text)
        page_size = payload.page_size if payload.page_size in {"letter", "a4"} else "letter"
        kwargs = {
            "resume": resume,
            "page_size": page_size,
            "recipient_name": strip_meta_text(payload.recipient_name or "") or None,
            "recipient_title": strip_meta_text(payload.recipient_title or "") or None,
            "organization": strip_meta_text(payload.organization or "") or None,
            "address": strip_meta_text(payload.address or "") or None,
            "subject": strip_meta_text(payload.subject or "") or None,
        }
        if payload.format == "docx":
            data = generate_cover_letter_docx(text, payload.name, **kwargs)
            return Response(
                data,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": "attachment; filename=cover-letter.docx"},
            )
        data = generate_cover_letter_pdf(text, payload.name, **kwargs)
        return Response(data, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=cover-letter.pdf"})

    @app.post("/api/preview")
    async def preview(request: Request, payload: ExportIn) -> dict[str, Any]:
        limiter.check(request)
        from app.pipeline.tailor import _strip_doc_placeholders
        from app.security.sanitize import sanitize_resume

        resume = sanitize_resume(_strip_doc_placeholders(ResumeDocument.model_validate(payload.resume)))
        page_size = payload.page_size if payload.page_size in {"letter", "a4"} else "letter"
        result = preview_resume(resume, payload.template_id, page_size)
        return {
            "page_count": result["page_count"],
            "validation": result["validation"],
            "template_id": payload.template_id,
            "pdf_base64": base64.b64encode(result["pdf"]).decode("ascii"),
        }

    @app.post("/api/preview-cover-letter")
    async def preview_cover(request: Request, payload: CoverExportIn) -> dict[str, Any]:
        limiter.check(request)
        from app.security.sanitize import sanitize_resume

        resume = sanitize_resume(ResumeDocument.model_validate(payload.resume)) if payload.resume else None
        result = preview_cover_letter(
            guard_text(payload.text),
            payload.name,
            resume=resume,
            page_size=payload.page_size if payload.page_size in {"letter", "a4"} else "letter",
            recipient_name=payload.recipient_name,
            recipient_title=payload.recipient_title,
            organization=payload.organization,
            address=payload.address,
            subject=payload.subject,
        )
        return {
            "page_count": result["page_count"],
            "validation": result["validation"],
            "pdf_base64": base64.b64encode(result["pdf"]).decode("ascii"),
        }

    @app.post("/api/export-json")
    async def export_json(payload: ExportIn) -> dict[str, Any]:
        from app.security.sanitize import sanitize_resume

        resume = sanitize_resume(ResumeDocument.model_validate(payload.resume))
        page_size = payload.page_size if payload.page_size in {"letter", "a4"} else "letter"
        pdf = generate_pdf(resume, payload.template_id, page_size)
        docx = generate_docx(resume, payload.template_id, page_size)
        return {
            "markdown": resume_to_markdown(resume),
            "pdf_base64": base64.b64encode(pdf).decode("ascii"),
            "docx_base64": base64.b64encode(docx).decode("ascii"),
        }

    if FRONTEND_DIST.exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{full_path:path}")
        async def spa(full_path: str) -> FileResponse:
            candidate = FRONTEND_DIST / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")

    return app


app = create_app()
