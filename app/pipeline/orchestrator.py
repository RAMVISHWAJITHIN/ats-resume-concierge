"""Root orchestrator: parse, analyze, score, tailor, validate, regenerate, re-score."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.analysis.jd_analyzer import analyze_job_description
from app.config import get_settings
from app.parsing.extract import extract_upload
from app.parsing.resume_parser import parse_resume_text, resume_to_markdown
from app.pipeline.jobs import jobs
from app.pipeline.tailor import apply_model_tailor, deterministic_tailor, diff_documents
from app.prompts import TAILOR_SYSTEM
from app.providers.base import LLMProvider, ModelUnavailable, ProviderNotConfigured
from app.providers.gemini import UNAVAILABLE_NOTICE
from app.schemas import JobDescription, ResumeDocument
from app.scoring.ats import score_document
from app.security.checkpoint import security_checkpoint
from app.security.guard import guard_resume, guard_text, strip_flagged_sentences
from app.security.injection import wrap_untrusted
from app.security.pii import strip_contact_for_model
from app.security.uploads import ValidatedUpload, validate_upload
from app.validation.claims import validate_claims

logger = logging.getLogger("ats_orchestrator")


def parse_resume_bytes(filename: str, content: bytes, content_type: str | None = None) -> ResumeDocument:
    upload = validate_upload(filename, content, content_type)
    extraction = extract_upload(upload)
    checkpoint = security_checkpoint(extraction.text)
    if checkpoint["status"] == "SECURITY_EVENT":
        raise PermissionError(checkpoint["message"])
    text = strip_flagged_sentences(checkpoint["clean_text"] or extraction.text)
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
    return parse_resume_text(
        strip_flagged_sentences(checkpoint["clean_text"]),
        filename=filename,
        source_format="txt",
    )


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
    resume = guard_resume(resume)
    clean_jd = guard_text(jd_text)

    progress("analyze", 20, "Analyzing the job description")
    jd = analyze_job_description(clean_jd)

    progress("baseline", 32, "Scoring the original resume")
    original_markdown = resume_to_markdown(resume)
    baseline = score_document(resume, clean_jd, jd=jd)

    progress("tailor", 48, "Tailoring wording to the role without adding new claims")
    tailored = deterministic_tailor(resume, jd)
    iterations = 0
    llm_used = False
    llm_notice: str | None = None

    if provider is None:
        llm_notice = (
            "AI rewriting was unavailable, so the deterministic path ran. "
            "Results use evidence-preserving wording from your resume."
        )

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
                if getattr(provider, "used_fallback", False):
                    llm_notice = getattr(provider, "last_notice", None)
                current = score_document(tailored.document, clean_jd, jd=jd)
                if current.total >= settings.target_ats_score:
                    break
                if current.total <= baseline.total + 0.2 and iterations > 1:
                    break
        except ProviderNotConfigured:
            provider = None
        except ModelUnavailable as exc:
            logger.warning(
                json.dumps(
                    {
                        "event": "LLM_MODEL_UNAVAILABLE",
                        "status": exc.status,
                        "model": exc.model,
                    }
                )
            )
            tailored = deterministic_tailor(resume, jd)
            llm_used = False
            llm_notice = UNAVAILABLE_NOTICE
        except Exception:
            logger.warning(json.dumps({"event": "LLM_TAILOR_FAILED"}))
            tailored = deterministic_tailor(resume, jd)
            llm_notice = (
                "Gemini rewriting failed. Results use evidence-preserving wording from your resume."
            )

    progress("validate", 82, "Validating every generated claim against the original resume")
    issues = validate_claims(resume, tailored.markdown)
    if any(issue.severity == "block" for issue in issues):
        tailored = deterministic_tailor(resume, jd)
        tailored.validation_issues = issues

    progress("score", 90, "Re-scoring the tailored resume")
    from app.security.sanitize import sanitize_resume

    resume = sanitize_resume(resume)
    tailored.document = sanitize_resume(tailored.document)
    tailored.changes = diff_documents(resume, tailored.document)
    original_markdown = resume_to_markdown(resume)
    markdown = resume_to_markdown(tailored.document)
    optimized_score = score_document(tailored.document, clean_jd, jd=jd)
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
            "changes_message": _changes_message(tailored.changes, llm_used),
            "score_note": (
                ""
                if optimized_score.total != baseline.total
                else "The optimized resume scores the same because no grounded improvement changed a scored field."
            ),
            "follow_up_questions": tailored.follow_up_questions,
            "placeholders": tailored.placeholders,
            "validation_issues": [issue.model_dump() for issue in tailored.validation_issues],
        },
        "job_description": jd.model_dump(),
        "iterations": iterations,
        "llm_used": llm_used,
        "llm_notice": llm_notice,
        "used_fallback_model": bool(getattr(provider, "used_fallback", False)) if provider else False,
        "ai_provider": getattr(provider, "name", None) if llm_used and provider else None,
        "ai_model": getattr(provider, "model", None) if llm_used and provider else None,
        "template_id": template_id,
        "disclaimer": optimized_score.disclaimer,
    }


def _changes_message(changes: list[Any], llm_used: bool) -> str:
    if changes:
        return ""
    message = "No wording changes were needed. Your bullets already match the job description."
    if not llm_used:
        return (
            "AI rewriting was unavailable, so the deterministic path ran. "
            + message
        )
    return message


def _tailor_user_prompt(resume: ResumeDocument, jd: JobDescription, current_markdown: str) -> str:
    return "\n\n".join(
        [
            wrap_untrusted("resume", strip_contact_for_model(resume.raw_text)),
            wrap_untrusted("job_description", jd.raw_text),
            "Current draft:\n" + strip_contact_for_model(current_markdown),
            (
                "Return JSON with keys: summary, technical_skills, experience "
                "(list of {title, employer, bullets}), projects "
                "(list of {name, bullets}), markdown, changes "
                "(list of {id, section, original, revised, rationale, evidence}), "
                "follow_up_questions, placeholders."
            ),
        ]
    )


def parse_jd_upload(filename: str, content: bytes, content_type: str | None = None) -> str:
    upload: ValidatedUpload = validate_upload(filename, content, content_type)
    extraction = extract_upload(upload)
    return extraction.text
