"""Page geometry, typography tokens, and one-page fitting tiers."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

PageSizeName = Literal["letter", "a4"]

PAGE_SIZES: dict[str, tuple[float, float]] = {
    "letter": (612.0, 792.0),
    "a4": (595.28, 841.89),
}

TEXT_COLOR = "#111111"
RULE_COLOR = "#111111"
LINK_COLOR = "#1F4E79"
FOOTER_SIZE = 9.0
FOOTER_FROM_BOTTOM = 18.0
MIN_CONTENT_FONT = 10.0
MIN_MARGIN = 28.8


@dataclass(frozen=True)
class TypeScale:
    name: float
    name_leading: float
    location: float
    location_leading: float
    contact: float
    contact_leading: float
    heading: float
    heading_leading: float
    primary: float
    primary_leading: float
    secondary: float
    secondary_leading: float
    body: float
    body_leading: float
    date: float
    date_leading: float


@dataclass(frozen=True)
class FitTier:
    index: int
    margin: float
    type: TypeScale
    after_header: float
    before_section: float
    after_rule: float
    between_entries: float
    between_bullets: float
    between_skills: float


def _scale(
    *,
    name: float,
    heading: float,
    heading_leading: float,
    primary: float,
    primary_leading: float,
    secondary: float,
    secondary_leading: float,
    body: float,
    body_leading: float,
) -> TypeScale:
    return TypeScale(
        name=name,
        name_leading=name + 4.0,
        location=secondary,
        location_leading=secondary_leading,
        contact=10.0,
        contact_leading=13.0 if body >= 10.5 else 12.0,
        heading=heading,
        heading_leading=heading_leading,
        primary=primary,
        primary_leading=primary_leading,
        secondary=secondary,
        secondary_leading=secondary_leading,
        body=body,
        body_leading=body_leading,
        date=secondary,
        date_leading=primary_leading,
    )


TIERS: tuple[FitTier, ...] = (
    FitTier(
        0,
        36.0,
        _scale(
            name=22,
            heading=12,
            heading_leading=14.5,
            primary=11,
            primary_leading=13.5,
            secondary=10.5,
            secondary_leading=13,
            body=10.5,
            body_leading=13,
        ),
        6.0,
        8.0,
        3.0,
        5.0,
        1.0,
        1.0,
    ),
    FitTier(
        1,
        36.0,
        _scale(
            name=22,
            heading=12,
            heading_leading=14.5,
            primary=11,
            primary_leading=13.5,
            secondary=10.5,
            secondary_leading=13,
            body=10.5,
            body_leading=12.75,
        ),
        6.0,
        6.0,
        2.0,
        3.0,
        0.5,
        0.5,
    ),
    FitTier(
        2,
        32.4,
        _scale(
            name=21,
            heading=11.5,
            heading_leading=13.5,
            primary=10.5,
            primary_leading=12.5,
            secondary=10.0,
            secondary_leading=12.0,
            body=10.0,
            body_leading=12.0,
        ),
        6.0,
        5.0,
        2.0,
        3.0,
        0.0,
        0.0,
    ),
    FitTier(
        3,
        28.8,
        _scale(
            name=20,
            heading=11.0,
            heading_leading=13.5,
            primary=10.5,
            primary_leading=12.5,
            secondary=10.0,
            secondary_leading=12.0,
            body=10.0,
            body_leading=11.75,
        ),
        6.0,
        4.0,
        2.0,
        2.0,
        0.0,
        0.0,
    ),
)


@dataclass(frozen=True)
class CoverScale:
    body: float
    leading: float
    gap: float
    margin_x: float
    margin_y: float
    name: float = 22.0
    name_leading: float = 26.0
    location: float = 10.5
    contact: float = 10.0


COVER_TIERS: tuple[CoverScale, ...] = (
    CoverScale(11.0, 14.5, 8.0, 54.0, 43.2),
    CoverScale(11.0, 14.5, 6.0, 54.0, 43.2),
    CoverScale(10.5, 13.5, 6.0, 54.0, 43.2),
    CoverScale(10.0, 12.5, 5.0, 36.0, 36.0),
)


def page_size(name: str) -> tuple[float, float]:
    return PAGE_SIZES.get(name, PAGE_SIZES["letter"])


def content_width(page: str, margin: float) -> float:
    width, _ = page_size(page)
    return width - (2.0 * margin)


def with_footer_margin(tier: FitTier, multipage: bool) -> FitTier:
    if not multipage:
        return tier
    # Footer sits 18 pt from the bottom and must stay 6 pt below content.
    needed = FOOTER_FROM_BOTTOM + FOOTER_SIZE + 6.0
    if tier.margin >= needed:
        return tier
    return replace(tier, margin=needed)


def assert_floors(tier: FitTier) -> None:
    sizes = [
        tier.type.body,
        tier.type.heading,
        tier.type.primary,
        tier.type.secondary,
        tier.type.contact,
        tier.type.location,
        tier.type.date,
        tier.type.name,
    ]
    if min(sizes) < MIN_CONTENT_FONT:
        raise ValueError("Resume content fonts must stay at or above 10 pt.")
    if tier.margin < MIN_MARGIN:
        raise ValueError("Resume margins must stay at or above 28.8 pt.")
