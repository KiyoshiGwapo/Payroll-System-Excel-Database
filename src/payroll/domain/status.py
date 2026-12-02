"""Payroll status state machine."""
from enum import Enum


class Status(str, Enum):
    DRAFT = "DRAFT"
    REVIEWED = "REVIEWED"
    FINALIZED = "FINALIZED"
    ADJUSTED = "ADJUSTED"


class InvalidTransition(ValueError):
    pass


ALLOWED: dict[Status, set[Status]] = {
    Status.DRAFT: {Status.REVIEWED},
    Status.REVIEWED: {Status.DRAFT, Status.FINALIZED},
    Status.FINALIZED: {Status.ADJUSTED},
    Status.ADJUSTED: {Status.ADJUSTED},
}


def check_transition(old: Status, new: Status) -> None:
    if new not in ALLOWED[old]:
        raise InvalidTransition(f"Cannot change payroll from {old.value} to {new.value}")
