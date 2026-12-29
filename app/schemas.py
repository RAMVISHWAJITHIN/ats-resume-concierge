"""Structured intermediate representations for resumes, jobs, and scores."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RequirementCategory = Literal["mandatory", "preferred", "optional", "contextual"]
RequirementKind = Literal[
    "technical_skill",
    "language",
    "framework",
    "library",
    "database",
    "cloud",
    "tool",
    "responsibility",
    "education",
    "certification",
    "experience",
    "soft_skill",
    "keyword",
    "terminology",
]


class ContactInfo(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    links: list[str] = Field(default_factory=list)


class ExperienceItem(BaseModel):
    title: str = ""
    employer: str = ""
    location: str | None = None
    start: str | None = None
    end: str | None = None
    bullets: list[str] = Field(default_factory=list)
    raw: str = ""


class ProjectItem(BaseModel):
    name: str = ""
    description: str = ""
    bullets: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    date: str | None = None
    start: str | None = None
    end: str | None = None
    links: list[str] = Field(default_factory=list)


class EducationItem(BaseModel):
    school: str = ""
    credential: str = ""
    field: str | None = None
    dates: str | None = None
    details: str = ""
    location: str | None = None


class ResumeDocument(BaseModel):
    source_filename: str = "resume.txt"
    source_format: str = "txt"
    raw_text: str = ""
    original_sha256: str = ""
    contact: ContactInfo = Field(default_factory=ContactInfo)
    summary: str = ""
    technical_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    other_sections: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    scanned_pdf: bool = False
    ocr_used: bool = False
    ocr_available: bool = False
    extraction_confidence: float = 0.0
    duplicate_sections: list[str] = Field(default_factory=list)


class Requirement(BaseModel):
    text: str
    category: RequirementCategory = "contextual"
    kind: RequirementKind = "keyword"
    weight: float = 1.0
    stated: bool = True


class JobDescription(BaseModel):
    raw_text: str = ""
    title: str | None = None
    seniority: str | None = None
    requirements: list[Requirement] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    terminology: list[str] = Field(default_factory=list)
    inferred_notes: list[str] = Field(default_factory=list)


class ScoreBreakdown(BaseModel):
    required_keywords: float = 0.0
    technical_skills: float = 0.0
    experience: float = 0.0
    projects: float = 0.0
    education: float = 0.0
    formatting: float = 0.0


class AtsScore(BaseModel):
    total: float
    qualification_total: float
    weights: dict[str, float]
    subscores: ScoreBreakdown
    required_coverage: float
    preferred_coverage: float
    matched_required: list[str] = Field(default_factory=list)
    missing_required: list[str] = Field(default_factory=list)
    matched_preferred: list[str] = Field(default_factory=list)
    missing_preferred: list[str] = Field(default_factory=list)
    weak_bullets: list[str] = Field(default_factory=list)
    vague_language: list[str] = Field(default_factory=list)
    repeated_words: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "ATS scores are estimates based on keyword, skill, experience, and formatting "
        "signals. They are not a guarantee of interview selection."
    )


class ClaimIssue(BaseModel):
    claim: str
    reason: str
    severity: Literal["block", "warn"] = "block"


class DiffChange(BaseModel):
    id: str
    section: str
    original: str
    revised: str
    rationale: str
    evidence: list[str] = Field(default_factory=list)
    accepted: bool = True


class TailoredResume(BaseModel):
    document: ResumeDocument
    markdown: str
    changes: list[DiffChange] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    placeholders: list[str] = Field(default_factory=list)
    validation_issues: list[ClaimIssue] = Field(default_factory=list)


class JobProgress(BaseModel):
    job_id: str
    status: Literal["queued", "running", "completed", "failed"]
    stage: str = "queued"
    percent: int = 0
    message: str = ""
    error: str | None = None
    result: dict[str, Any] | None = None
