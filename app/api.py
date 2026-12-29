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
    enhance_bullets,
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
)
from app.generation.templates import list_templates
from app.parsing.resume_parser import resume_to_markdown
from app.pipeline.jobs import jobs
from app.pipeline.orchestrator import (
    optimize_resume,
    parse_jd_upload,
    parse_resume_bytes,
    parse_text_document,
)
from app.pipeline.tempfiles import cleanup_temp, temp_file_count
from app.providers.base import ProviderNotConfigured
from app.providers.gemini import get_provider
from app.schemas import ResumeDocument
from app.scoring.ats import score_resume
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
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; script-src 'self'; connect-src 'self'"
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
    question: str


class ExportIn(BaseModel):
    resume: dict[str, Any]
    template_id: str = "professional_classic"
    format: str = "pdf"


class CoverExportIn(BaseModel):
    text: str
    name: str | None = None
    format: str = "pdf"


def _provider_or_none():
    settings = get_settings()
    if not settings.gemini_configured:
        return None
    try:
        return get_provider()
    except ProviderNotConfigured:
        return None


def _resume_from_payload(resume_text: str | None, resume: dict[str, Any] | None) -> ResumeDocument:
    if resume:
        return ResumeDocument.model_validate(resume)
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
    origins = settings.cors_origin_list or ["http://localhost:8000"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(SecurityHeadersMiddleware)

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        cleanup_temp()
        return {
            "status": "ok",
            "service": "ats-resume-concierge",
            "gemini_configured": settings.gemini_configured,
            "ocr_available": __import__("app.parsing.extract", fromlist=["ocr_available"]).ocr_available(),
            "temp_files": temp_file_count(),
        }

    @app.get("/api/meta")
    async def meta() -> dict[str, Any]:
        return {
            "name": "ATS Resume Concierge",
            "tagline": "Your next opportunity starts with a better resume.",
            "mission": "Making professional, AI-powered resume assistance accessible to everyone.",
            "gemini_configured": settings.gemini_configured,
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
        except (UploadError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = analyze_job_description(jd_text)
        return {"text": jd_text, "analysis": analysis.model_dump()}

    @app.post("/api/analyze")
    async def analyze(request: Request, payload: TextResumeIn) -> dict[str, Any]:
        limiter.check(request)
        resume = parse_text_document(payload.text, payload.filename)
        return analyze_resume_only(resume)

    @app.post("/api/score")
    async def score(request: Request, payload: OptimizeIn) -> dict[str, Any]:
        limiter.check(request)
        resume = _resume_from_payload(payload.resume_text, payload.resume)
        markdown = resume_to_markdown(resume)
        result = score_resume(markdown, payload.job_description, resume=resume, source_resume=resume)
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
        job = jobs.create()
        task = asyncio.create_task(
            _run_optimize(job.job_id, resume, payload.job_description, payload.template_id)
        )
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)
        return {"job_id": job.job_id, "status": job.status}

    @app.get("/api/jobs/{job_id}")
    async def job_status(request: Request, job_id: str) -> dict[str, Any]:
        limiter.check(request)
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found or expired.")
        return job.model_dump()

    @app.post("/api/match")
    async def match(request: Request, payload: MatchIn) -> dict[str, Any]:
        limiter.check(request)
        resume = parse_text_document(payload.resume_text)
        return match_jobs(resume, payload.job_descriptions)

    @app.post("/api/skills-gap")
    async def gap(request: Request, payload: OptimizeIn) -> dict[str, Any]:
        limiter.check(request)
        resume = _resume_from_payload(payload.resume_text, payload.resume)
        return skills_gap(resume, payload.job_description)

    @app.post("/api/enhance-bullets")
    async def bullets(request: Request, payload: TextResumeIn) -> dict[str, Any]:
        limiter.check(request)
        resume = parse_text_document(payload.text, payload.filename)
        return enhance_bullets(resume)

    @app.post("/api/summary")
    async def summary(request: Request, payload: TextResumeIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = parse_text_document(payload.text, payload.filename)
        return await generate_summary(resume, _provider_or_none())

    @app.post("/api/cover-letter")
    async def cover(request: Request, payload: OptimizeIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = _resume_from_payload(payload.resume_text, payload.resume)
        return await generate_cover_letter(resume, payload.job_description, _provider_or_none())

    @app.post("/api/interview")
    async def interview(request: Request, payload: OptimizeIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = _resume_from_payload(payload.resume_text, payload.resume)
        return await interview_prep(resume, payload.job_description, _provider_or_none())

    @app.post("/api/linkedin")
    async def linkedin(request: Request, payload: TextResumeIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = parse_text_document(payload.text, payload.filename)
        return await linkedin_optimize(resume, _provider_or_none())

    @app.post("/api/chat")
    async def chat(request: Request, payload: ChatIn) -> dict[str, Any]:
        limiter.check(request, ai=True)
        resume = parse_text_document(payload.resume_text)
        return await resume_chat(resume, payload.question, _provider_or_none())

    @app.post("/api/export")
    async def export(request: Request, payload: ExportIn) -> Response:
        limiter.check(request)
        resume = ResumeDocument.model_validate(payload.resume)
        fmt = payload.format.lower()
        if fmt == "pdf":
            data = generate_pdf(resume, payload.template_id)
            return Response(data, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=resume.pdf"})
        if fmt == "docx":
            data = generate_docx(resume, payload.template_id)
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
        if payload.format == "docx":
            data = generate_cover_letter_docx(payload.text, payload.name)
            return Response(
                data,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": "attachment; filename=cover-letter.docx"},
            )
        data = generate_cover_letter_pdf(payload.text, payload.name)
        return Response(data, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=cover-letter.pdf"})

    @app.post("/api/export-json")
    async def export_json(payload: ExportIn) -> dict[str, Any]:
        resume = ResumeDocument.model_validate(payload.resume)
        pdf = generate_pdf(resume, payload.template_id)
        docx = generate_docx(resume, payload.template_id)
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
