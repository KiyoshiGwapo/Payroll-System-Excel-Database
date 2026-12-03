"""Small helpers shared by the views. No tkinter here."""
from decimal import Decimal, InvalidOperation

from payroll.domain.models import Attendance
from payroll.services.attendance_service import ATTENDANCE_FIELDS

ATTENDANCE_LABELS = {
    "regular_days": "Regular days worked", "paid_leave_days": "Paid leave days",
    "unpaid_leave_days": "Unpaid leave days", "absences": "Absences (days)",
    "ot_hours": "Overtime hours", "nd_hours": "Night differential hours",
    "holiday_hours": "Regular holiday hours", "special_holiday_hours": "Special holiday hours",
    "rest_day_hours": "Rest day hours", "late_minutes": "Late (minutes)",
    "undertime_minutes": "Undertime (minutes)",
}


def parse_decimal(text, label: str = "Value", allow_blank_zero: bool = True) -> Decimal:
    s = str(text if text is not None else "").strip().replace(",", "")
    if s == "":
        if allow_blank_zero:
            return Decimal(0)
        raise ValueError(f"{label} is required.")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"{label} must be a number.") from None
    if not d.is_finite():
        raise ValueError(f"{label} must be a number.")
    return d


def parse_attendance(values: dict) -> Attendance:
    """Turn the manual-entry form (field -> text) into an Attendance. Blank means 0."""
    parsed = {}
    for f in ATTENDANCE_FIELDS:
        d = parse_decimal(values.get(f), ATTENDANCE_LABELS[f])
        if d < 0:
            raise ValueError(f"{ATTENDANCE_LABELS[f]} cannot be negative.")
        parsed[f] = d
    return Attendance(**parsed)


def fmt_money(value) -> str:
    try:
        return f"{Decimal(str(value)):,.2f}"
    except (InvalidOperation, ValueError):
        return ""


def friendly_error(exc: BaseException) -> str:
    """Service errors are already written for HR. Anything unexpected gets a generic line."""
    if isinstance(exc, KeyError) and exc.args:
        return str(exc.args[0])
    if isinstance(exc, OSError) and exc.errno is not None:
        return "The payroll file could not be saved. Close it in Excel and try again."
    if isinstance(exc, (ValueError, PermissionError)) or type(exc).__module__.startswith("payroll"):
        return str(exc)
    return "Something went wrong and nothing was changed. Please try again or ask for help."
