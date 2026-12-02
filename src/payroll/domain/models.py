"""Domain models. Frozen dataclasses; all money/quantity values are Decimal."""
from dataclasses import dataclass, fields
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from payroll.domain.money import D

_SALARY_TYPES = ("DAILY", "MONTHLY")
_SCHEDULES = ("SEMI_MONTHLY", "MONTHLY")
_ALLOCATIONS = ("HALF", "DAYS_BASED")
_ABSENCE_METHODS = ("DAILY_RATE", "NONE")
_PER_MINUTE_METHODS = ("PER_MINUTE", "NONE")


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _dec(value, col: str = "value", ident: str = "?") -> Decimal:
    """Convert to a finite Decimal; floats go via str. Errors name column and id."""
    try:
        if isinstance(value, Decimal):
            result = value
        elif isinstance(value, bool):
            raise ValueError("bool is not a number")
        elif isinstance(value, float):
            result = D(str(value))
        elif isinstance(value, str):
            result = D(value.strip())
        elif isinstance(value, int):
            result = D(value)
        else:
            raise ValueError(f"unsupported type {type(value).__name__}")
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{col} for {ident}: not a valid number") from exc
    if not result.is_finite():
        raise ValueError(f"{col} for {ident}: number must be finite")
    return result


def _dec_or_none(value, col: str, ident: str) -> Decimal | None:
    return None if _blank(value) else _dec(value, col, ident)


def _req_dec(row: dict, ident: str, *keys: str) -> Decimal:
    value = _get(row, *keys)
    if _blank(value):
        raise ValueError(f"{keys[0]} for {ident}: required value is blank")
    return _dec(value, keys[0], ident)


def _flag(value, col: str, ident: str) -> bool:
    if _blank(value):
        return True
    if isinstance(value, bool):
        return value
    text = str(value).strip().upper()
    if text == "TRUE":
        return True
    if text == "FALSE":
        return False
    raise ValueError(f"{col} for {ident}: not a valid TRUE/FALSE flag")


def _date(value, col: str, ident: str) -> date | None:
    if _blank(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{col} for {ident}: not a valid ISO date") from exc


def _get(row: dict, *keys):
    """First non-blank value among the keys (sheet column name, then field name)."""
    for key in keys:
        if key in row and not _blank(row[key]):
            return row[key]
    return None


def _req_text(row: dict, ident: str, *keys: str) -> str:
    value = _get(row, *keys)
    if value is None:
        raise ValueError(f"{keys[0]} for {ident}: required value is blank")
    return str(value).strip()


def _check_choice(name: str, value: str, allowed: tuple[str, ...], ident: str) -> None:
    if value not in allowed:
        raise ValueError(f"{name} for {ident}: must be one of {allowed}")


def _check_decimal(name: str, value, ident: str, optional: bool = False) -> None:
    if value is None and optional:
        return
    if not isinstance(value, Decimal):
        raise ValueError(f"{name} for {ident}: must be a Decimal")
    if not value.is_finite():
        raise ValueError(f"{name} for {ident}: must be finite")


@dataclass(frozen=True)
class Employee:
    employee_id: str
    salary_type: str
    schedule: str
    daily_rate: Decimal | None
    monthly_salary: Decimal | None
    salary_rule_id: str
    sss_enabled: bool = True
    philhealth_enabled: bool = True
    pagibig_enabled: bool = True
    tax_enabled: bool = True
    pagibig_custom_ee: Decimal | None = None
    date_hired: date | None = None
    date_separated: date | None = None

    def __post_init__(self):
        eid = self.employee_id
        _check_choice("salary_type", self.salary_type, _SALARY_TYPES, eid)
        _check_choice("schedule", self.schedule, _SCHEDULES, eid)
        _check_decimal("daily_rate", self.daily_rate, eid, optional=True)
        _check_decimal("monthly_salary", self.monthly_salary, eid, optional=True)
        _check_decimal("pagibig_custom_ee", self.pagibig_custom_ee, eid, optional=True)
        if self.salary_type == "DAILY" and self.daily_rate is None:
            raise ValueError(f"daily_rate for {eid}: required for DAILY employee")
        if self.salary_type == "MONTHLY" and self.monthly_salary is None:
            raise ValueError(f"monthly_salary for {eid}: required for MONTHLY employee")


@dataclass(frozen=True)
class SalaryRule:
    rule_id: str
    working_days_per_month: Decimal
    hours_per_day: Decimal
    semi_monthly_allocation: str
    absence_method: str
    late_method: str
    undertime_method: str
    ot_mult: Decimal
    nd_mult: Decimal
    rest_day_mult: Decimal
    regular_holiday_mult: Decimal
    special_holiday_mult: Decimal

    def __post_init__(self):
        rid = self.rule_id
        for name in ("working_days_per_month", "hours_per_day", "ot_mult", "nd_mult",
                     "rest_day_mult", "regular_holiday_mult", "special_holiday_mult"):
            _check_decimal(name, getattr(self, name), rid)
        if self.working_days_per_month <= 0:
            raise ValueError(f"working_days_per_month for {rid}: must be positive")
        if self.hours_per_day <= 0:
            raise ValueError(f"hours_per_day for {rid}: must be positive")
        _check_choice("semi_monthly_allocation", self.semi_monthly_allocation, _ALLOCATIONS, rid)
        _check_choice("absence_method", self.absence_method, _ABSENCE_METHODS, rid)
        _check_choice("late_method", self.late_method, _PER_MINUTE_METHODS, rid)
        _check_choice("undertime_method", self.undertime_method, _PER_MINUTE_METHODS, rid)


@dataclass(frozen=True)
class Attendance:
    regular_days: Decimal = D(0)
    paid_leave_days: Decimal = D(0)
    unpaid_leave_days: Decimal = D(0)
    absences: Decimal = D(0)
    ot_hours: Decimal = D(0)
    nd_hours: Decimal = D(0)
    holiday_hours: Decimal = D(0)
    special_holiday_hours: Decimal = D(0)
    rest_day_hours: Decimal = D(0)
    late_minutes: Decimal = D(0)
    undertime_minutes: Decimal = D(0)

    def __post_init__(self):
        for f in fields(self):
            value = getattr(self, f.name)
            if not isinstance(value, Decimal):
                raise ValueError(f"{f.name} must be a Decimal")
            if not value.is_finite():
                raise ValueError(f"{f.name} must be finite")
            if value < 0:
                raise ValueError(f"{f.name} must not be negative")


@dataclass(frozen=True)
class PayrollResult:
    basic_salary: Decimal
    ot_pay: Decimal
    nd_pay: Decimal
    holiday_pay: Decimal
    rest_day_pay: Decimal
    other_earnings: Decimal
    total_earnings: Decimal
    gross_salary: Decimal
    late_deduction: Decimal
    undertime_deduction: Decimal
    absence_deduction: Decimal
    sss_ee: Decimal
    philhealth_ee: Decimal
    pagibig_ee: Decimal
    withholding_tax: Decimal
    other_deductions: Decimal
    total_deductions: Decimal
    net_pay: Decimal
    sss_er: Decimal
    sss_ec: Decimal
    philhealth_er: Decimal
    pagibig_er: Decimal
    warnings: tuple[str, ...] = ()


def employee_from_row(row: dict) -> Employee:
    """Build an Employee from a workbook row (sheet or field column names)."""
    eid = _req_text(row, "employee row", "employee_id")
    rule_id = _req_text(row, eid, "salary_rule_id")
    return Employee(
        employee_id=eid,
        salary_type=_req_text(row, eid, "salary_type").upper(),
        schedule=_req_text(row, eid, "pay_schedule", "schedule").upper(),
        daily_rate=_dec_or_none(row.get("daily_rate"), "daily_rate", eid),
        monthly_salary=_dec_or_none(row.get("monthly_salary"), "monthly_salary", eid),
        salary_rule_id=rule_id,
        sss_enabled=_flag(row.get("sss_enabled"), "sss_enabled", eid),
        philhealth_enabled=_flag(row.get("philhealth_enabled"), "philhealth_enabled", eid),
        pagibig_enabled=_flag(row.get("pagibig_enabled"), "pagibig_enabled", eid),
        tax_enabled=_flag(row.get("tax_enabled"), "tax_enabled", eid),
        pagibig_custom_ee=_dec_or_none(row.get("pagibig_custom_ee"), "pagibig_custom_ee", eid),
        date_hired=_date(row.get("date_hired"), "date_hired", eid),
        date_separated=_date(row.get("date_separated"), "date_separated", eid),
    )


def salary_rule_from_row(row: dict) -> SalaryRule:
    """Build a SalaryRule from a workbook row (sheet or field column names)."""
    rid = _req_text(row, "salary rule row", "rule_id")

    def text(*keys):
        return _req_text(row, rid, *keys).upper()

    def num(*keys):
        return _req_dec(row, rid, *keys)

    return SalaryRule(
        rule_id=rid,
        working_days_per_month=num("working_days_per_month"),
        hours_per_day=num("hours_per_day"),
        semi_monthly_allocation=text("semi_monthly_allocation"),
        absence_method=text("absence_deduction_method", "absence_method"),
        late_method=text("late_deduction_method", "late_method"),
        undertime_method=text("undertime_deduction_method", "undertime_method"),
        ot_mult=num("ot_multiplier", "ot_mult"),
        nd_mult=num("nd_multiplier", "nd_mult"),
        rest_day_mult=num("rest_day_multiplier", "rest_day_mult"),
        regular_holiday_mult=num("regular_holiday_multiplier", "regular_holiday_mult"),
        special_holiday_mult=num("special_holiday_multiplier", "special_holiday_mult"),
    )
