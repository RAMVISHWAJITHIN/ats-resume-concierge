"""Build a deterministic layout plan from structured resume JSON."""

from __future__ import annotations

from app.generation.layout import FitTier, content_width
from app.generation.metrics import string_width
from app.generation.model import Block, LayoutPlan, Run
from app.generation.normalize import (
    allowed_href,
    collapse,
    contact_items,
    display_link,
    education_secondary,
    format_dates,
    skill_groups,
    split_certification,
    strip_bullet,
    wrap_contact_lines,
)
from app.generation.templates import get_template, section_heading, section_order
from app.schemas import ResumeDocument

HEADING_MAP = {
    "summary": "SUMMARY",
    "experience": "EXPERIENCE",
    "projects": "PROJECTS",
    "skills": "TECHNICAL SKILLS",
    "education": "EDUCATION",
    "certifications": "CERTIFICATIONS",
    "achievements": "ACHIEVEMENTS",
    "publications": "PUBLICATIONS",
}


def _runs(text: str, *, bold: bool = False, italic: bool = False, link: str | None = None) -> list[Run]:
    value = collapse(text)
    return [Run(text=value, bold=bold, italic=italic, link=link)] if value else []


def _join_runs(parts: list[list[Run]], separator: str = " | ") -> list[Run]:
    out: list[Run] = []
    for part in parts:
        if not part:
            continue
        if out:
            out.append(Run(text=separator))
        out.extend(part)
    return out


def _plain(runs: list[Run]) -> str:
    return "".join(run.text for run in runs)


def build_resume_plan(
    resume: ResumeDocument,
    template_id: str,
    tier: FitTier,
    page_size: str = "letter",
) -> LayoutPlan:
    template = get_template(template_id)
    family_size = tier.type.contact
    width = content_width(page_size, tier.margin)
    blocks: list[Block] = []
    tokens: list[str] = []
    links: list[str] = []

    def add(block: Block) -> None:
        blocks.append(block)
        left = _plain(block.runs)
        right = _plain(block.right)
        text = " ".join(part for part in [left, right] if part)
        if text:
            tokens.append(text)
        for run in block.runs + block.right:
            if run.link:
                links.append(run.link)

    name = collapse(resume.contact.name)
    if name:
        add(Block(kind="name", runs=_runs(name, bold=True)))
    location = collapse(resume.contact.location)
    if location:
        add(Block(kind="location", runs=_runs(location)))
    items = contact_items(resume.contact)
    if items:
        def measure(text: str) -> float:
            from app.generation.fonts import face_name

            return string_width(text, face_name(template["family"]), family_size)

        for line in wrap_contact_lines(items, width, measure):
            runs: list[Run] = []
            for index, item in enumerate(line):
                if index:
                    runs.append(Run(text=" | "))
                runs.append(item)
            add(Block(kind="contact", runs=runs))
    if blocks:
        blocks[-1].space_after = tier.after_header

    first_section = True
    order = section_order(template_id)
    extras = [key for key in resume.other_sections if key not in order]
    for key in [*order, *extras]:
        section_blocks = _section_blocks(resume, key, template, tier)
        if not section_blocks:
            continue
        heading = section_heading(key, template)
        before = 0.0 if first_section else tier.before_section
        add(
            Block(
                kind="heading",
                runs=_runs(heading, bold=True),
                space_before=before,
                space_after=tier.after_rule,
                keep_with_next=True,
                section=key,
            )
        )
        first_section = False
        for index, block in enumerate(section_blocks):
            last = index == len(section_blocks) - 1
            if block.kind == "bullet" and not last and section_blocks[index + 1].kind == "bullet":
                block.space_after = tier.between_bullets
            elif block.kind == "skill" and not last:
                block.space_after = tier.between_skills
            elif not last and block.entry_id and (
                index + 1 == len(section_blocks) or section_blocks[index + 1].entry_id != block.entry_id
            ):
                block.space_after = tier.between_entries
            add(block)
        if section_blocks:
            section_blocks[0].keep_with_next = True
            # Keep heading with first entry header and first bullet.
            blocks[-len(section_blocks) - 1].keep_with_next = True

    return LayoutPlan(
        blocks=blocks,
        title=name or "Resume",
        page_size=page_size,
        kind="resume",
        expected_tokens=tokens,
        links=list(dict.fromkeys(links)),
    )


def _section_blocks(resume: ResumeDocument, key: str, template: dict[str, str], tier: FitTier) -> list[Block]:
    if key == "summary":
        text = collapse(resume.summary)
        return [Block(kind="body", runs=_runs(text), section=key)] if text else []
    if key == "skills":
        groups = skill_groups(resume)
        blocks = []
        for label, items in groups:
            runs = []
            if label:
                runs.append(Run(text=f"{label}:", bold=True))
                runs.append(Run(text=f" {items}"))
            else:
                runs.append(Run(text=items))
            blocks.append(Block(kind="skill", runs=runs, section=key, entry_id=label or "skills"))
        return blocks
    if key == "experience":
        blocks: list[Block] = []
        for index, job in enumerate(resume.experience):
            entry_id = f"exp-{index}"
            employer = collapse(job.employer)
            title = collapse(job.title)
            dates = format_dates(job.start, job.end)
            location = collapse(job.location)
            primary_left = employer or title
            if employer and location and location.lower() not in employer.lower():
                primary_left = f"{employer}, {location}"
                location = ""
            secondary_left = title if employer else ""
            if not primary_left and not job.bullets:
                continue
            blocks.append(
                Block(
                    kind="primary",
                    runs=_runs(primary_left, bold=True),
                    right=_runs(dates, bold=True),
                    keep_with_next=True,
                    section=key,
                    entry_id=entry_id,
                )
            )
            if secondary_left or location:
                blocks.append(
                    Block(
                        kind="secondary",
                        runs=_runs(secondary_left, italic=True),
                        right=_runs(location, italic=True),
                        keep_with_next=bool(job.bullets),
                        section=key,
                        entry_id=entry_id,
                    )
                )
            for bullet in job.bullets:
                text = strip_bullet(bullet)
                if text:
                    blocks.append(Block(kind="bullet", runs=_runs(text), section=key, entry_id=entry_id))
        return blocks
    if key == "projects":
        blocks = []
        for index, project in enumerate(resume.projects):
            entry_id = f"proj-{index}"
            name = collapse(project.name)
            techs = ", ".join(collapse(item) for item in project.technologies if collapse(item))
            date = format_dates(getattr(project, "start", None), getattr(project, "end", None), getattr(project, "date", None))
            left_parts = [_runs(name, bold=True)]
            if techs:
                left_parts.append(_runs(techs))
            project_links = list(getattr(project, "links", []) or [])
            for link in project_links:
                left_parts.append([Run(text=display_link(link), link=allowed_href(link))])
            left = _join_runs(left_parts)
            if not left and not project.bullets and not collapse(project.description):
                continue
            blocks.append(
                Block(
                    kind="primary",
                    runs=left or _runs(name or "Project", bold=True),
                    right=_runs(date, bold=True),
                    keep_with_next=True,
                    section=key,
                    entry_id=entry_id,
                )
            )
            description = collapse(project.description)
            bullets = [strip_bullet(item) for item in project.bullets if strip_bullet(item)]
            unique_bullets: list[str] = []
            desc_key = " ".join(description.lower().split()).rstrip(".")
            for bullet in bullets:
                bullet_key = " ".join(bullet.lower().split()).rstrip(".")
                if desc_key and bullet_key == desc_key:
                    continue
                if description and bullet.lower().startswith(description.lower()) and bullet.lower() != description.lower():
                    bullet = bullet[len(description) :].strip(" :-")
                if not bullet:
                    continue
                if any(bullet.lower().rstrip(".") == existing.lower().rstrip(".") for existing in unique_bullets):
                    continue
                unique_bullets.append(bullet)
            bullets = unique_bullets
            if description and not any(description.lower() in bullet.lower() for bullet in bullets):
                blocks.append(
                    Block(
                        kind="body",
                        runs=_runs(description),
                        keep_with_next=bool(bullets),
                        section=key,
                        entry_id=entry_id,
                    )
                )
            for bullet in bullets:
                blocks.append(Block(kind="bullet", runs=_runs(bullet), section=key, entry_id=entry_id))
        return blocks
    if key == "education":
        blocks = []
        for index, edu in enumerate(resume.education):
            entry_id = f"edu-{index}"
            school = collapse(edu.school)
            credential = education_secondary(edu.credential, edu.field, edu.details)
            dates = format_dates(None, None, edu.dates)
            location = collapse(getattr(edu, "location", None))
            primary = school or credential
            secondary = credential if school else ""
            if not primary:
                continue
            blocks.append(
                Block(
                    kind="primary",
                    runs=_runs(primary, bold=True),
                    right=_runs(dates, bold=True),
                    keep_with_next=bool(secondary or location or edu.details),
                    section=key,
                    entry_id=entry_id,
                )
            )
            if secondary or location:
                blocks.append(
                    Block(
                        kind="secondary",
                        runs=_runs(secondary, italic=True),
                        right=_runs(location, italic=True),
                        section=key,
                        entry_id=entry_id,
                    )
                )
            details = collapse(edu.details)
            if details and details not in {school, credential, dates}:
                # Extra details become a bullet only when they add information.
                leftover = details
                for part in [school, edu.credential, edu.field or "", dates]:
                    leftover = leftover.replace(collapse(part), "")
                leftover = collapse(leftover.strip(" ,;|-"))
                if leftover and leftover.lower() not in {school.lower(), credential.lower()}:
                    blocks.append(Block(kind="bullet", runs=_runs(leftover), section=key, entry_id=entry_id))
        return blocks
    if key == "certifications":
        blocks = []
        for index, cert in enumerate(resume.certifications):
            name, issuer = split_certification(cert)
            if not name:
                continue
            runs = [Run(text=name, bold=True)]
            if issuer:
                runs.append(Run(text=f" — {issuer}"))
            blocks.append(Block(kind="bullet", runs=runs, section=key, entry_id=f"cert-{index}"))
        return blocks
    if key == "achievements":
        return [
            Block(kind="bullet", runs=_runs(strip_bullet(item)), section=key, entry_id=f"ach-{index}")
            for index, item in enumerate(resume.achievements)
            if strip_bullet(item)
        ]
    raw = resume.other_sections.get(key, "")
    blocks = []
    for index, line in enumerate(raw.splitlines()):
        text = strip_bullet(line)
        if not text:
            continue
        blocks.append(Block(kind="bullet", runs=_runs(text), section=key, entry_id=f"{key}-{index}"))
    return blocks
