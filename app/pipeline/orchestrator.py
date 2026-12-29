"""Root orchestrator: parse, analyze, score, tailor, validate, regenerate, re-score."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.analysis.jd_analyzer import analyze_job_description
from app.config import get_settings
from app.generation.documents import render_markdown
from app.parsing.extract import extract_upload
from app.parsing.resume_parser import parse_resume_text, resume_to_markdown
from app.pipeline.jobs import jobs
from app.pipeline.tailor import apply_model_tailor, deterministic_tailor
from app.prompts import TAILOR_SYSTEM
from app.providers.base import LLMProvider, ProviderNotConfigured
from app.schemas import JobDescription, ResumeDocument
from app.scoring.ats import score_resume
from app.security.checkpoint import security_checkpoint
from app.security.injection import wrap_untrusted
from app.security.uploads import ValidatedUpload, validate_upload
from app.validation.claims import validate_claims

logger = logging.getLogger("ats_orchestrator")


def parse_resume_bytes(filename: str, content: bytes, content_type: str | None = None) -> ResumeDocument:
    upload = validate_upload(filename, content, content_type)
    extraction = extract_upload(upload)
    checkpoint = security_checkpoint(extraction.text)
    if checkpoint["status"] == "SECURITY_EVENT":
        raise PermissionError(checkpoint["message"])
    text = checkpoint["clean_text"] or extraction.text
    return parse_resume_text(
        text,
        filename=upload.filename,
        source_format=upload.detected_type,
        extraction=extraction,
        original_bytes=content,
    )


def parse_text_document(text: str, filename: str = "resume.txt") -> ResumeDocument:
    checkpoint = security_checkpoint(text)
    if checkpoint["status"] == "SECURITY_EVENT":
        raise PermissionError(checkpoint["message"])
    if checkpoint["status"] == "WARNING" and not checkpoint["clean_text"]:
        raise ValueError(checkpoint["message"])
    return parse_resume_text(checkpoint["clean_text"], filename=filename, source_format="txt")


async def optimize_resume(
    *,
    resume: ResumeDocument,
    jd_text: str,
    provider: LLMProvider | None,
    template_id: str = "professional_classic",
    job_id: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()

    def progress(stage: str, percent: int, message: str) -> None:
        if job_id:
            jobs.update(job_id, status="running", stage=stage, percent=percent, message=message)

    progress("security", 8, "Checking documents for unsafe instructions")
    jd_check = security_checkpoint(jd_text)
    if jd_check["status"] == "SECURITY_EVENT":
        raise PermissionError(jd_check["message"])
    clean_jd = jd_check["clean_text"] or jd_text

    progress("analyze", 20, "Analyzing the job description")
    jd = analyze_job_description(clean_jd)

    progress("baseline", 32, "Scoring the original resume")
    original_markdown = resume_to_markdown(resume)
    baseline = score_resume(original_markdown, clean_jd, resume=resume, jd=jd, source_resume=resume)

    progress("tailor", 48, "Tailoring wording to the role without adding new claims")
    tailored = deterministic_tailor(resume, jd)
    iterations = 0
    llm_used = False

    if provider is not None:
        try:
            while iterations < settings.max_iterations:
                iterations += 1
                progress("tailor", 48 + iterations * 8, f"Optimization pass {iterations}")
                payload = await provider.generate_json(
                    system=TAILOR_SYSTEM,
                    user=_tailor_user_prompt(resume, jd, tailored.markdown),
                    schema_name="tailored_resume",
                )
                candidate = apply_model_tailor(resume, payload)
                issues = validate_claims(resume, candidate.markdown)
                if any(issue.severity == "block" for issue in issues):
                    logger.info(json.dumps({"event": "VALIDATION_FALLBACK", "iteration": iterations}))
                    candidate = deterministic_tailor(resume, jd)
                    candidate.validation_issues = issues
                tailored = candidate
                llm_used = True
                current = score_resume(
                    tailored.markdown,
                    clean_jd,
                    resume=tailored.document,
                    jd=jd,
                    source_resume=resume,
                )
                if current.total >= settings.target_ats_score:
                    break
                if current.total <= baseline.total + 0.2 and iterations > 1:
                    break
        except ProviderNotConfigured:
            provider = None
        except Exception:
            logger.warning(json.dumps({"event": "LLM_TAILOR_FAILED"}))
            tailored = deterministic_tailor(resume, jd)

    progress("validate", 82, "Validating every generated claim against the original resume")
    issues = validate_claims(resume, tailored.markdown)
    if any(issue.severity == "block" for issue in issues):
        tailored = deterministic_tailor(resume, jd)
        tailored.validation_issues = issues

    progress("score", 90, "Re-scoring the tailored resume")
    optimized_score = score_resume(
        tailored.markdown,
        clean_jd,
        resume=tailored.document,
        jd=jd,
        source_resume=resume,
    )
    markdown = render_markdown(tailored.document, template_id)
    progress("complete", 100, "Optimization complete")
    return {
        "original": {
            "resume": resume.model_dump(),
            "markdown": original_markdown,
            "score": baseline.model_dump(),
        },
        "optimized": {
            "resume": tailored.document.model_dump(),
            "markdown": markdown,
            "score": optimized_score.model_dump(),
            "changes": [change.model_dump() for change in tailored.changes],
            "follow_up_questions": tailored.follow_up_questions,
            "placeholders": tailored.placeholders,
            "validation_issues": [issue.model_dump() for issue in tailored.validation_issues],
        },
        "job_description": jd.model_dump(),
        "iterations": iterations,
        "llm_used": llm_used,
        "template_id": template_id,
        "disclaimer": optimized_score.disclaimer,
    }


def _tailor_user_prompt(resume: ResumeDocument, jd: JobDescription, current_markdown: str) -> str:
    return "\n\n".join(
        [
            wrap_untrusted("resume", resume.raw_text),
            wrap_untrusted("job_description", jd.raw_text),
            "Current draft:\n" + current_markdown,
            (
                "Return JSON with keys: summary, technical_skills, experience "
                "(list of {title, employer, bullets}), markdown, changes "
                "(list of {id, section, original, revised, rationale, evidence}), "
                "follow_up_questions, placeholders."
            ),
        ]
    )


def parse_jd_upload(filename: str, content: bytes, content_type: str | None = None) -> str:
    upload: ValidatedUpload = validate_upload(filename, content, content_type)
    extraction = extract_upload(upload)
    return extraction.text
