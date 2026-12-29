"""Structured layout model shared by PDF and DOCX renderers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

BlockKind = Literal[
    "name",
    "location",
    "contact",
    "heading",
    "primary",
    "secondary",
    "body",
    "bullet",
    "skill",
    "spacer",
    "rule",
    "cover_date",
    "cover_line",
    "cover_subject",
    "cover_greeting",
    "cover_body",
    "cover_signoff",
    "cover_signname",
]


@dataclass
class Run:
    text: str
    bold: bool = False
    italic: bool = False
    link: str | None = None


@dataclass
class Block:
    kind: BlockKind
    runs: list[Run] = field(default_factory=list)
    right: list[Run] = field(default_factory=list)
    space_before: float = 0.0
    space_after: float = 0.0
    keep_with_next: bool = False
    keep_together: bool = True
    section: str = ""
    entry_id: str = ""


@dataclass
class LayoutPlan:
    blocks: list[Block]
    title: str
    page_size: str
    kind: Literal["resume", "cover"] = "resume"
    expected_tokens: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
