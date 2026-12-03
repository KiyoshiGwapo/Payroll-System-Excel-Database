"""Status badges: color + icon + text together (DESIGN.md section 3)."""
from dataclasses import dataclass

from payroll.domain.status import Status


@dataclass(frozen=True)
class BadgeStyle:
    color: str
    icon: str
    label: str


_STYLES = {
    Status.DRAFT: BadgeStyle("#6B7280", "\u270E", "Draft"),
    Status.REVIEWED: BadgeStyle("#2563EB", "\u2714", "Reviewed"),
    Status.FINALIZED: BadgeStyle("#16A34A", "\U0001F512", "Finalized"),
    Status.ADJUSTED: BadgeStyle("#D97706", "\u00B1", "Adjusted"),
}


def badge_style(status) -> BadgeStyle:
    return _STYLES[Status(str(getattr(status, "value", status)).strip().upper())]


def badge_text(status) -> str:
    s = badge_style(status)
    return f"{s.icon} {s.label}"
