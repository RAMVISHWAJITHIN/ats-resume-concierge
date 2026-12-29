"""Integrated career features grounded in the uploaded resume."""

from __future__ import annotations

import re
from typing import Any

from app.analysis.jd_analyzer import analyze_job_description
from app.parsing.resume_parser import resume_to_markdown
from app.pipeline.tailor import apply_model_tailor, deterministic_tailor, diff_documents
from app.prompts import (
    CHAT_SYSTEM,
    COVER_LETTER_SYSTEM,
    INTERVIEW_SYSTEM,
    LINKEDIN_SYSTEM,
    SUMMARY_SYSTEM,
    TAILOR_SYSTEM,
)
from app.providers.base import LLMProvider
from app.schemas import ResumeDocument
from app.scoring.ats import VAGUE_PHRASES, score_resume
from app.security.injection import wrap_untrusted
from app.security.pii import strip_contact_for_model
from app.validation.claims import validate_chat_answer, validate_claims


def _looks_fragment(text: str) -> bool:
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        if re.search(r"\b(?:during|after|before|while|in)\b[^.]{0,48},\s+[a-z]+(?:ed|t)\b", sentence, re.I):
            return True
        if re.match(r"^(?:created|built|developed|implemented|maintained|wrote|designed)\b", sentence, re.I):
            return True
    return False


def _without_gender(text: str) -> str:
    cleaned, _flags = rewrite_pronouns(text)
    return cleaned


def rewrite_pronouns(text: str) -> tuple[str, list[str]]:
    cleaned = text
    cleaned = re.sub(r"\b(with|for|to|from)\s+(her|his)\s+", r"\1 the ", cleaned, flags=re.I)
    cleaned = re.sub(
        r"(^|[.!?]\s+)(she|he)\s+has\s+experience\s+building\s+",
        r"\1Experienced in building ",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(
        r"(^|[.!?]\s+)(she|he)\s+has\s+experience\s+(in|with)\s+",
        r"\1Experienced \3 ",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"(^|[.!?]\s+)has\s+experience\s+building\s+", r"\1Experienced in building ", cleaned, flags=re.I)
    cleaned = re.sub(r"(^|[.!?]\s+)(she|he)\s+is\s+", r"\1", cleaned, flags=re.I)
    cleaned = re.sub(r"(^|[.!?]\s+)(she|he)\s+", r"\1", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(her|his)\s+", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(she|he|hers|him)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,;:!?])", r"\1", cleaned)
    pieces = re.split(r"([.!?]\s+)", cleaned.strip(" ,"))
    rebuilt: list[str] = []
    for piece in pieces:
        if piece and piece[0].islower():
            piece = piece[0].upper() + piece[1:]
        rebuilt.append(piece)
    result = "".join(rebuilt).strip()
    if result != text and _looks_fragment(result):
        return text, ["Pronoun cleanup would leave a sentence fragment, so the original wording was kept."]
    return result, []


def analyze_resume_only(resume: ResumeDocument) -> dict[str, Any]:
    markdown = resume_to_markdown(resume)
    generic_jd = "Required: communication. Preferred: collaboration."
    score = score_resume(markdown, generic_jd, resume=resume)
    vague = [phrase for phrase in VAGUE_PHRASES if phrase in resume.raw_text.lower()]
    missing = []
    if not resume.contact.email:
        missing.append("email")
    if not resume.experience:
        missing.append("experience section")
    if not resume.technical_skills:
        missing.append("skills section")
    if not resume.education:
        missing.append("education section")
    return {
        "resume": resume.model_dump(),
        "markdown": markdown,
        "structure_score": score.subscores.formatting,
        "vague_language": vague,
        "missing_sections": missing,
        "warnings": resume.warnings,
        "extraction_confidence": resume.extraction_confidence,
        "recommendations": [
            "Use standard headings such as Experience, Education, and Skills.",
            "Keep a single-column layout with clear dates.",
            *(["Replace vague phrases with specific evidence."] if vague else []),
            *(["Add missing sections if they apply: " + ", ".join(missing)] if missing else []),
        ],
    }


def _split_education(items: list[str], jd, resume: ResumeDocument) -> tuple[list[str], list[dict[str, str]]]:
    from app.scoring.ats import education_requirement_status

    skills: list[str] = []
    education: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        if _is_education_requirement(item, jd):
            key = item.lower()
            if key not in seen:
                education.append({"requirement": item, "status": education_requirement_status(resume, item)})
                seen.add(key)
        else:
            skills.append(item)
    return skills, education


def match_jobs(resume: ResumeDocument, job_descriptions: list[str]) -> dict[str, Any]:
    results = []
    markdown = resume_to_markdown(resume)
    for index, jd_text in enumerate(job_descriptions):
        jd = analyze_job_description(jd_text)
        score = score_resume(markdown, jd_text, resume=resume, jd=jd, source_resume=resume)
        matched_skills, matched_edu = _split_education(score.matched_required, jd, resume)
        missing_skills, missing_edu = _split_education(score.missing_required, jd, resume)
        title = jd.title or f"Job {index + 1}"
        title = re.sub(r"^(job\s*title|title|role)\s*:\s*", "", title, flags=re.I).strip()
        results.append(
            {
                "index": index,
                "title": title,
                "seniority": jd.seniority,
                "score": score.model_dump(),
                "match_percent": score.total,
                "matched_required": matched_skills,
                "missing_required": missing_skills,
                "education_requirements": matched_edu + missing_edu,
            }
        )
    results.sort(key=lambda item: item["score"]["total"], reverse=True)
    return {"matches": results}


def _is_education_requirement(text: str, jd) -> bool:
    lowered = text.lower()
    if any(req.text == text and req.kind == "education" for req in jd.requirements):
        return True
    return any(token in lowered for token in ["bachelor", "master", "degree", "b.tech", "b.e"])


def _learning_note(skill: str, required: bool) -> str:
    level = "required" if required else "preferred"
    return (
        f"{skill} is a {level} skill on this job description and is not evidenced on the resume. "
        f"Study {skill} with a small project before adding it."
    )


def skills_gap(resume: ResumeDocument, jd_text: str) -> dict[str, Any]:
    from app.scoring.ats import education_requirement_status, score_document

    jd = analyze_job_description(jd_text)
    score = score_document(resume, jd_text, jd=jd)
    missing_all = score.missing_required + score.missing_preferred
    education_items = []
    missing_skills = []
    for item in missing_all + score.matched_required + score.matched_preferred:
        if _is_education_requirement(item, jd):
            status = education_requirement_status(resume, item)
            education_items.append({"requirement": item, "status": status})
        elif item in missing_all:
            missing_skills.append(item)
    # Keep unique education rows.
    unique_edu = []
    seen_edu = set()
    for item in education_items:
        key = item["requirement"].lower()
        if key not in seen_edu:
            unique_edu.append(item)
            seen_edu.add(key)
    matched_skills = [
        item
        for item in score.matched_required + score.matched_preferred
        if not _is_education_requirement(item, jd)
    ]
    priorities = []
    for skill in missing_skills:
        required = skill in score.missing_required
        priorities.append(
            {
                "skill": skill,
                "priority": "high" if required else "medium",
                "note": _learning_note(skill, required),
            }
        )
    return {
        "matched_required": matched_skills,
        "missing": missing_skills,
        "learning_priorities": priorities,
        "education_requirements": unique_edu,
        "disclaimer": "Missing skills are not added to the resume. This list is for learning, not keyword stuffing.",
    }


def enhance_bullets(resume: ResumeDocument) -> dict[str, Any]:
    tailored = deterministic_tailor(resume, analyze_job_description(resume.raw_text[:500] or "role"))
    return {
        "markdown": tailored.markdown,
        "changes": [change.model_dump() for change in tailored.changes],
        "follow_up_questions": tailored.follow_up_questions,
        "validation_issues": [issue.model_dump() for issue in tailored.validation_issues],
        "llm_used": False,
    }


async def enhance_bullets_with_model(resume: ResumeDocument, provider: LLMProvider | None) -> dict[str, Any]:
    if provider is None:
        return enhance_bullets(resume)
    payload = await provider.generate_json(
        system=TAILOR_SYSTEM,
        user=wrap_untrusted("resume", strip_contact_for_model(resume.raw_text))
        + "\nRewrite bullets only. Return JSON with experience and projects bullets.",
        schema_name="enhance_bullets",
    )
    tailored = apply_model_tailor(resume, payload)
    from app.validation.claims import bullet_is_grounded

    reverted = False
    def _source_for(bullet: str, sources: list[str]) -> str:
        if not sources:
            return ""
        bullet_tokens = set(re.findall(r"[a-z0-9]+", bullet.lower()))
        return max(
            sources,
            key=lambda item: len(bullet_tokens & set(re.findall(r"[a-z0-9]+", item.lower()))),
        )

    for index, job in enumerate(tailored.document.experience):
        source_bullets = resume.experience[index].bullets if index < len(resume.experience) else []
        grounded = []
        for bullet in job.bullets:
            source = _source_for(bullet, source_bullets)
            if source and not bullet_is_grounded(source, bullet, resume):
                grounded.append(source)
                reverted = True
            else:
                grounded.append(bullet)
        job.bullets = grounded
    for index, project in enumerate(tailored.document.projects):
        source_bullets = resume.projects[index].bullets if index < len(resume.projects) else []
        grounded = []
        for bullet in project.bullets:
            source = _source_for(bullet, source_bullets)
            if source and not bullet_is_grounded(source, bullet, resume):
                grounded.append(source)
                reverted = True
            elif not source and not bullet_is_grounded(resume.raw_text, bullet, resume):
                reverted = True
            else:
                grounded.append(bullet)
        project.bullets = grounded
    if reverted:
        tailored.markdown = resume_to_markdown(tailored.document)
        tailored.changes = diff_documents(resume, tailored.document)
    if tailored.markdown.strip() == resume_to_markdown(resume).strip():
        from app.providers.base import ModelOutputError

        raise ModelOutputError("The model returned no usable bullet rewrites.")
    return {
        "markdown": tailored.markdown,
        "changes": [change.model_dump() for change in tailored.changes],
        "follow_up_questions": tailored.follow_up_questions,
        "validation_issues": [issue.model_dump() for issue in tailored.validation_issues],
        "llm_used": True,
    }


async def generate_summary(resume: ResumeDocument, provider: LLMProvider | None) -> dict[str, Any]:
    if provider is None:
        skills = ", ".join(resume.technical_skills[:8])
        role = resume.experience[0].title if resume.experience else "professional"
        summary = f"{role} with experience in {skills}." if skills else f"{role}."
        if resume.summary:
            summary = resume.summary
        return {"summary": summary, "llm_used": False, "evidence": [resume.summary or role]}
    payload = await provider.generate_json(
        system=SUMMARY_SYSTEM,
        user=wrap_untrusted("resume", strip_contact_for_model(resume.raw_text)) + "\nReturn JSON: {summary, evidence}.",
        schema_name="summary",
    )
    summary, pronoun_flags = rewrite_pronouns(str(payload.get("summary") or resume.summary))
    issues = validate_claims(resume, summary)
    if any(issue.severity == "block" for issue in issues):
        summary = resume.summary or summary
    return {
        "summary": summary,
        "llm_used": True,
        "validation_issues": [i.model_dump() for i in issues],
        "pronoun_flags": pronoun_flags,
    }


def _first_person_clause(bullet: str) -> str:
    text = re.sub(r"\s+", " ", bullet).strip().rstrip(".")
    if not text:
        return ""
    responsible = re.match(r"^responsible for\s+(.*)$", text, re.I)
    if responsible:
        rest = responsible.group(1).strip()
        if rest:
            rest = rest[0].lower() + rest[1:]
            return f"I worked on {rest}"
        return "I handled the work listed on my resume"
    if re.match(r"^i\s+", text, re.I):
        return "I " + text.split(None, 1)[1]
    return "I " + text[0].lower() + text[1:]


def _role_with_article(title: str) -> str:
    cleaned = title.strip()
    if not cleaned:
        return "a professional"
    if re.match(r"^(a|an|the)\s+", cleaned, re.I):
        return cleaned
    article = "an" if cleaned[0].lower() in "aeiou" else "a"
    return f"{article} {cleaned}"


def _deterministic_cover_paragraphs(resume: ResumeDocument, role: str) -> list[str]:
    skills = [skill for skill in resume.technical_skills[:6] if skill.strip()]
    paragraphs = [f"I am applying for {role}."]
    if skills:
        paragraphs[0] += f" My background includes {', '.join(skills)}."
    elif resume.summary:
        paragraphs[0] += f" {resume.summary.strip()}"

    job = resume.experience[0] if resume.experience else None
    if job:
        title = _role_with_article(job.title) if job.title else "a professional"
        lead = f"{title} at {job.employer}" if job.employer else title
        clauses = [_first_person_clause(item) for item in job.bullets[:2] if item.strip()]
        if clauses:
            detail = clauses[0] if len(clauses) == 1 else f"{clauses[0]}, and {clauses[1]}"
            paragraphs.append(f"As {lead}, {detail}.")
        else:
            paragraphs.append(f"My resume lists my work as {lead}.")
    elif resume.projects:
        project = resume.projects[0]
        detail = project.bullets[0] if project.bullets else project.description
        if detail:
            paragraphs.append(f"In my {project.name} project, {_first_person_clause(detail)}.")
        else:
            paragraphs.append(f"One project on my resume is {project.name}.")

    if resume.projects and job:
        project = resume.projects[0]
        detail = project.bullets[0] if project.bullets else project.description
        if detail:
            paragraphs.append(f"In my {project.name} project, {_first_person_clause(detail)}.")
        else:
            paragraphs.append(f"My resume also lists {project.name}.")
    elif resume.education:
        edu = resume.education[0]
        credential = " ".join(bit for bit in [edu.credential, edu.field] if bit).strip()
        school = edu.school or "my university"
        if credential:
            paragraphs.append(f"I studied {credential} at {school}.")
        else:
            paragraphs.append(f"I studied at {school}.")

    paragraphs.append("Thank you for your consideration.")
    return paragraphs[:5]


async def generate_cover_letter(
    resume: ResumeDocument,
    jd_text: str,
    provider: LLMProvider | None,
) -> dict[str, Any]:
    jd = analyze_job_description(jd_text)
    name = resume.contact.name or "Candidate"
    role = re.sub(r"^(job\s*title|title|role)\s*:\s*", "", jd.title or "the role", flags=re.I).strip() or "the role"
    fallback_paragraphs = _deterministic_cover_paragraphs(resume, role)
    fallback = "Dear Hiring Manager,\n\n" + "\n\n".join(fallback_paragraphs) + f"\n{name}\n"
    if provider is None:
        return {
            "cover_letter": fallback,
            "paragraphs": fallback_paragraphs,
            "llm_used": False,
            "validation_issues": [],
        }
    payload = await provider.generate_json(
        system=COVER_LETTER_SYSTEM,
        user="\n\n".join(
            [
                wrap_untrusted("resume", strip_contact_for_model(resume.raw_text)),
                wrap_untrusted("job_description", jd_text),
                "Return JSON: {paragraphs, cover_letter}. paragraphs must be 3 to 5 short body paragraphs only. "
                "Do not include a greeting, date, recipient block, or sign-off in paragraphs.",
            ]
        ),
        schema_name="cover_letter",
    )
    raw_paragraphs = payload.get("paragraphs")
    paragraphs = [str(item).strip() for item in raw_paragraphs if str(item).strip()] if isinstance(raw_paragraphs, list) else []
    letter = "\n\n".join(paragraphs) or str(payload.get("cover_letter") or fallback)
    issues = validate_claims(resume, letter)
    if any(issue.severity == "block" for issue in issues):
        letter = fallback
        paragraphs = fallback_paragraphs
    return {
        "cover_letter": letter,
        "paragraphs": paragraphs,
        "llm_used": True,
        "validation_issues": [issue.model_dump() for issue in issues],
    }


def _ground_interview_questions(payload: dict[str, Any], resume: ResumeDocument) -> dict[str, Any]:
    source = " ".join(
        [
            resume.raw_text,
            resume.summary,
            " ".join(resume.technical_skills),
            " ".join(bullet for job in resume.experience for bullet in job.bullets),
            " ".join(project.name + " " + project.description + " " + " ".join(project.bullets) for project in resume.projects),
        ]
    ).lower()
    academic_ok = "academic" in source
    grounded: dict[str, Any] = {}
    for key, value in payload.items():
        if not isinstance(value, list):
            grounded[key] = value
            continue
        items = []
        for item in value:
            if isinstance(item, str):
                text = item if academic_ok else re.sub(r"\bacademic\s+", "", item, flags=re.I)
                items.append(text)
                continue
            if not isinstance(item, dict):
                continue
            question = str(item.get("question") or "")
            if not academic_ok:
                question = re.sub(r"\bacademic\s+", "", question, flags=re.I)
            points = []
            for point in item.get("answer_points") or []:
                text = str(point)
                tokens = [tok for tok in re.findall(r"[A-Za-z][A-Za-z0-9+.#-]{2,}", text) if tok.lower() not in {"the", "and", "your", "resume", "with", "from"}]
                if tokens and not any(tok.lower() in source for tok in tokens[:4]):
                    continue
                points.append(text)
            if not points:
                skill = resume.technical_skills[0] if resume.technical_skills else "the experience listed on the resume"
                points = [f"Use only evidence from the resume, such as {skill}."]
            items.append({"question": question, "why": item.get("why") or "", "answer_points": points})
        grounded[key] = items
    return grounded


async def interview_prep(
    resume: ResumeDocument,
    jd_text: str,
    provider: LLMProvider | None,
) -> dict[str, Any]:
    jd = analyze_job_description(jd_text)
    skills = resume.technical_skills[:4]
    evidence = resume.experience[0].bullets[:2] if resume.experience else []
    questions = {
        "technical": [
            {
                "question": f"Walk through a project where you used {skill}.",
                "why": f"The resume lists {skill}, so the interviewer can check how you applied it.",
                "answer_points": [
                    f"Name the project or role on your resume that used {skill}.",
                    *(evidence[:1] or ["Describe the problem, your actions, and the outcome using only resume facts."]),
                ],
            }
            for skill in skills
        ]
        or [
            {
                "question": "Describe a technical problem you solved using tools listed on your resume.",
                "why": "This checks whether listed tools were used in real work.",
                "answer_points": ["Use a tool already named on the resume.", "Do not invent a metric."],
            }
        ],
        "behavioral": [
            {
                "question": "Tell me about a time you handled a difficult stakeholder situation.",
                "why": "Behavioral questions check judgment using situations you can evidence.",
                "answer_points": ["Use a real situation from your experience.", "Keep the outcome factual."],
            },
            {
                "question": "Describe a mistake you made and what you changed afterward.",
                "why": "This checks ownership and learning without requiring invented results.",
                "answer_points": ["Choose a real example.", "Describe the change you made."],
            },
        ],
        "project": [
            {
                "question": f"What was your specific contribution to {project.name}?",
                "why": f"The resume includes the project {project.name}.",
                "answer_points": project.bullets[:2] or [project.description or "Describe only the work listed for this project."],
            }
            for project in resume.projects[:3]
        ]
        or [
            {
                "question": "Pick one resume project and explain the problem, your actions, and the outcome.",
                "why": "Project questions check ownership of work already listed.",
                "answer_points": ["Stay within the project description on the resume."],
            }
        ],
        "role": [
            {
                "question": f"Why are you a fit for {jd.title or 'this role'} based on your actual experience?",
                "why": "This checks alignment between the job description and resume evidence.",
                "answer_points": [
                    resume.summary or "Use the summary and experience already on the resume.",
                    *([f"Relevant listed skills: {', '.join(skills[:3])}."] if skills else []),
                ],
            },
            {
                "question": "Which required skills do you already have, and which are you still learning?",
                "why": "This separates evidenced skills from gaps.",
                "answer_points": ["Only claim skills that appear on the resume.", "Name gaps honestly."],
            },
        ],
        "frameworks": [
            {
                "question": "Use STAR: Situation, Task, Action, Result — only with results you can evidence.",
                "why": "A shared structure keeps answers specific.",
                "answer_points": ["Situation and task from a real role.", "Result only if the resume already states it."],
            },
            {
                "question": "If you lack a metric, describe scope and outcome qualitatively rather than inventing a number.",
                "why": "This prevents unsupported claims.",
                "answer_points": ["Describe scope from the resume.", "Do not invent percentages or revenue."],
            },
        ],
    }
    if provider is None:
        return {"questions": questions, "llm_used": False}
    payload = await provider.generate_json(
        system=INTERVIEW_SYSTEM,
        user="\n\n".join(
            [
                wrap_untrusted("resume", strip_contact_for_model(resume.raw_text)),
                wrap_untrusted("job_description", jd_text),
                "Return JSON: {technical, behavioral, project, role, frameworks}. Each item may be a string or {question, why, answer_points}.",
            ]
        ),
        schema_name="interview",
    )
    return {"questions": _ground_interview_questions(payload, resume), "llm_used": True}


async def linkedin_optimize(resume: ResumeDocument, provider: LLMProvider | None) -> dict[str, Any]:
    from app.pipeline.tailor import _clean_summary, _grammar_check_about, _strengthen_bullet
    from app.security.sanitize import sanitize_resume

    resume = sanitize_resume(resume)

    headline = resume.experience[0].title if resume.experience else (resume.contact.name or "Professional")
    about = resume.summary or resume_to_markdown(resume)[:800]
    source_bullets = [bullet for job in resume.experience for bullet in job.bullets]
    if provider is None:
        return {
            "headline": _without_gender(headline),
            "about": _without_gender(_grammar_check_about(_clean_summary(about))),
            "experience_bullets": [_strengthen_bullet(bullet) for bullet in source_bullets],
            "llm_used": False,
        }
    payload = await provider.generate_json(
        system=LINKEDIN_SYSTEM,
        user=wrap_untrusted("resume", strip_contact_for_model(resume.raw_text))
        + "\nReturn JSON: {headline, about, experience_bullets}.",
        schema_name="linkedin",
    )
    blob = " ".join(str(payload.get(key, "")) for key in ["headline", "about"])
    issues = validate_claims(resume, blob)
    if any(issue.severity == "block" for issue in issues):
        return {
            "headline": _without_gender(headline),
            "about": _without_gender(_grammar_check_about(_clean_summary(about))),
            "experience_bullets": [_strengthen_bullet(bullet) for bullet in source_bullets],
            "llm_used": True,
            "validation_issues": [i.model_dump() for i in issues],
        }
    about_text = _without_gender(_grammar_check_about(_clean_summary(str(payload.get("about") or about))))
    for job in resume.experience:
        if job.title:
            about_text = re.sub(rf"\bduring\s+{re.escape(job.title)}\b", f"as a {job.title}", about_text, flags=re.I)
    payload["about"] = about_text
    payload["headline"] = _without_gender(str(payload.get("headline") or headline))
    model_bullets = payload.get("experience_bullets") or source_bullets
    payload["experience_bullets"] = [_strengthen_bullet(str(item)) for item in model_bullets]
    payload["llm_used"] = True
    return payload


async def resume_chat(
    resume: ResumeDocument,
    question: str,
    provider: LLMProvider | None,
) -> dict[str, Any]:
    if provider is None:
        # Deterministic grounded answer without inventing content.
        lowered = question.lower()
        if "skill" in lowered:
            answer = "Skills listed on the resume: " + (", ".join(resume.technical_skills) or "none extracted") + "."
        elif "experience" in lowered or "work" in lowered:
            roles = [f"{job.title} at {job.employer}".strip() for job in resume.experience]
            answer = "Experience extracted from the resume: " + ("; ".join(roles) or "none extracted") + "."
        else:
            answer = (
                "Gemini is not configured, so I can only answer from extracted resume fields. "
                f"Name: {resume.contact.name or 'unknown'}. "
                f"Sections found: experience={len(resume.experience)}, projects={len(resume.projects)}."
            )
        return {"answer": answer, "llm_used": False}
    text = await provider.generate_text(
        system=CHAT_SYSTEM,
        user=wrap_untrusted("resume", strip_contact_for_model(resume.raw_text)) + "\n\nQuestion:\n" + question,
    )
    issues = validate_chat_answer(resume, text)
    if any(issue.severity == "block" for issue in issues):
        text = "I can only answer from evidence on the uploaded resume. Please rephrase using details that appear there."
    return {"answer": text, "llm_used": True, "validation_issues": [i.model_dump() for i in issues]}
