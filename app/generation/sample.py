"""Synthetic sample resume used for template previews. No real personal data."""

from __future__ import annotations

from app.schemas import ContactInfo, EducationItem, ExperienceItem, ProjectItem, ResumeDocument

SAMPLE_RESUME = ResumeDocument(
    source_filename="sample-resume.txt",
    source_format="txt",
    raw_text="Jordan Hale sample resume for template previews.",
    contact=ContactInfo(
        name="Jordan Hale",
        email="jordan.hale@example.com",
        phone="415-555-0148",
        location="Oakland, CA",
        links=["https://github.com/jordanhale", "https://linkedin.com/in/jordanhale"],
    ),
    summary="Backend engineer who builds reliable APIs and data services for internal tools.",
    technical_skills=["Python", "FastAPI", "PostgreSQL", "Docker", "AWS"],
    soft_skills=["Communication", "Mentoring"],
    experience=[
        ExperienceItem(
            title="Software Engineer",
            employer="Northwind Analytics",
            location="Oakland, CA",
            start="Jan 2022",
            end="Present",
            bullets=[
                "Developed FastAPI services for order processing.",
                "Implemented PostgreSQL queries for weekly reporting.",
            ],
        ),
        ExperienceItem(
            title="Junior Developer",
            employer="Contoso Labs",
            location="Remote",
            start="Jun 2019",
            end="Dec 2021",
            bullets=["Built internal REST APIs in Python."],
        ),
    ],
    projects=[
        ProjectItem(
            name="Course Planner",
            description="Scheduling helper for university students.",
            bullets=["Built a course planner with Python and SQL."],
            technologies=["Python", "SQL"],
        )
    ],
    education=[
        EducationItem(
            school="University of Washington",
            credential="B.S.",
            field="Software Engineering",
            dates="2019",
            details="",
        )
    ],
    certifications=["AWS Cloud Practitioner — Amazon"],
    achievements=["Hackathon finalist for an internal tools prototype."],
)
