"""Which buttons each status offers (DESIGN.md section 4), narrowed by the user's role.

Role checks are also enforced in the service layer; this only decides what is shown.
"""
from payroll.domain.status import Status
from payroll.services.access import can

# action id -> permission it needs
_NEEDS = {
    "edit_attendance": "enter_attendance", "edit_other_items": "edit_draft",
    "recalculate": "edit_draft", "mark_reviewed": "review", "delete": "edit_draft",
    "view": "view", "return_to_draft": "return_to_draft", "finalize": "finalize",
    "print": "view", "export": "view", "add_adjustment": "adjust",
    "view_adjustments": "view",
}

_BY_STATUS: dict[Status, tuple[str, ...]] = {
    Status.DRAFT: ("edit_attendance", "edit_other_items", "recalculate", "mark_reviewed", "delete"),
    Status.REVIEWED: ("view", "return_to_draft", "finalize"),
    Status.FINALIZED: ("view", "print", "export", "add_adjustment"),
    Status.ADJUSTED: ("view", "print", "export", "add_adjustment", "view_adjustments"),
}


def actions_for_status(status, role: str | None = None) -> list[str]:
    """Actions for a status. With a role, only those the role may do."""
    acts = _BY_STATUS[Status(str(getattr(status, "value", status)).strip().upper())]
    if role is None:
        return list(acts)
    return [a for a in acts if can(role, _NEEDS[a])]


FINALIZE_TEXT = ("Finalize payroll for {employee}, {period}? Finalized payroll cannot be "
                 "edited. Corrections must be made through adjustments.")


def finalize_confirmation(employee: str, period: str) -> str:
    return FINALIZE_TEXT.format(employee=employee, period=period)
