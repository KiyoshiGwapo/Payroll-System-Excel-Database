"""Payroll periods: semi-monthly cutoffs and full months."""
import calendar
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Period:
    period_id: str
    schedule: str  # "SEMI_MONTHLY" or "MONTHLY"
    start: date
    end: date
    cutoff_no: int | None


def semi_monthly_periods(year: int, month: int) -> tuple[Period, Period]:
    last = calendar.monthrange(year, month)[1]
    prefix = f"{year:04d}-{month:02d}"
    first = Period(f"{prefix}-A", "SEMI_MONTHLY", date(year, month, 1), date(year, month, 15), 1)
    second = Period(f"{prefix}-B", "SEMI_MONTHLY", date(year, month, 16), date(year, month, last), 2)
    return first, second


def monthly_period(year: int, month: int) -> Period:
    last = calendar.monthrange(year, month)[1]
    return Period(f"{year:04d}-{month:02d}-M", "MONTHLY", date(year, month, 1), date(year, month, last), None)
