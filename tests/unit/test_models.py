from dataclasses import FrozenInstanceError
from datetime import date, datetime
from decimal import Decimal

import pytest

from payroll.domain.models import (
    Attendance,
    Employee,
    PayrollResult,
    SalaryRule,
    employee_from_row,
    salary_rule_from_row,
)
from payroll.domain.money import D


def _emp_row(**over):
    row = {
        "employee_id": "EMP-0001",
        "salary_type": "DAILY",
        "pay_schedule": "SEMI_MONTHLY",
        "daily_rate": 600.1,
        "monthly_salary": None,
        "salary_rule_id": "RULE-1",
        "sss_enabled": True,
        "philhealth_enabled": "TRUE",
        "pagibig_enabled": "false",
        "tax_enabled": None,
        "pagibig_custom_ee": 200,
        "date_hired": datetime(2024, 1, 15, 0, 0),
        "date_separated": "2026-12-31",
    }
    row.update(over)
    return row


def _rule_row(**over):
    row = {
        "rule_id": "RULE-1",
        "working_days_per_month": 21.75,
        "hours_per_day": 8,
        "semi_monthly_allocation": "HALF",
        "absence_deduction_method": "DAILY_RATE",
        "late_deduction_method": "PER_MINUTE",
        "undertime_deduction_method": "NONE",
        "ot_multiplier": 1.25,
        "nd_multiplier": 0.1,
        "rest_day_multiplier": 1.3,
        "regular_holiday_multiplier": 2,
        "special_holiday_multiplier": 1.3,
    }
    row.update(over)
    return row


def test_employee_from_row_parses_flags():
    e = employee_from_row(_emp_row())
    assert e.sss_enabled is True
    assert e.philhealth_enabled is True
    assert e.pagibig_enabled is False
    assert e.tax_enabled is True
    assert e.schedule == "SEMI_MONTHLY"
    assert e.pagibig_custom_ee == Decimal("200")
    assert e.date_hired == date(2024, 1, 15)
    assert e.date_separated == date(2026, 12, 31)


def test_float_converts_exactly():
    e = employee_from_row(_emp_row())
    assert e.daily_rate == Decimal("600.1")
    assert isinstance(e.daily_rate, Decimal)


def test_blank_pagibig_custom_is_none():
    assert employee_from_row(_emp_row(pagibig_custom_ee=None)).pagibig_custom_ee is None
    assert employee_from_row(_emp_row(pagibig_custom_ee="")).pagibig_custom_ee is None


def test_blank_dates_none():
    e = employee_from_row(_emp_row(date_hired=None, date_separated=""))
    assert e.date_hired is None and e.date_separated is None


def test_date_object_passthrough():
    e = employee_from_row(_emp_row(date_hired=date(2025, 2, 3)))
    assert e.date_hired == date(2025, 2, 3)


@pytest.mark.parametrize("raw,expected", [
    (True, True), (False, False), ("TRUE", True), ("false", False),
    ("True", True), ("FALSE", False), (None, True), ("", True),
])
def test_flag_parsing(raw, expected):
    assert employee_from_row(_emp_row(sss_enabled=raw)).sss_enabled is expected


def test_daily_without_rate_raises():
    with pytest.raises(ValueError):
        employee_from_row(_emp_row(daily_rate=None))


def test_monthly_without_salary_raises():
    with pytest.raises(ValueError):
        employee_from_row(_emp_row(salary_type="MONTHLY", daily_rate=None))


def test_monthly_ok():
    e = employee_from_row(_emp_row(salary_type="MONTHLY", daily_rate=None, monthly_salary=30000))
    assert e.monthly_salary == Decimal("30000")


def test_employee_frozen():
    with pytest.raises(FrozenInstanceError):
        employee_from_row(_emp_row()).employee_id = "X"


def test_salary_rule_from_row():
    r = salary_rule_from_row(_rule_row())
    assert r.working_days_per_month == Decimal("21.75")
    assert r.hours_per_day == Decimal("8")
    assert r.semi_monthly_allocation == "HALF"
    assert r.absence_method == "DAILY_RATE"
    assert r.undertime_method == "NONE"
    assert r.nd_mult == Decimal("0.1")
    assert r.regular_holiday_mult == Decimal("2")


def test_salary_rule_unknown_method_raises():
    with pytest.raises(ValueError):
        salary_rule_from_row(_rule_row(late_deduction_method="WEIRD"))
    with pytest.raises(ValueError):
        salary_rule_from_row(_rule_row(absence_deduction_method="WEIRD"))
    with pytest.raises(ValueError):
        salary_rule_from_row(_rule_row(semi_monthly_allocation="WEIRD"))


def test_salary_rule_direct_unknown_method_raises():
    r = salary_rule_from_row(_rule_row())
    with pytest.raises(ValueError):
        SalaryRule(**{**r.__dict__, "undertime_method": "BAD"})


def test_attendance_defaults_zero():
    a = Attendance()
    for name in ("regular_days", "paid_leave_days", "unpaid_leave_days", "absences",
                 "ot_hours", "nd_hours", "holiday_hours", "special_holiday_hours", "rest_day_hours",
                 "late_minutes", "undertime_minutes"):
        assert getattr(a, name) == D(0)


def test_negative_attendance_rejected():
    with pytest.raises(ValueError):
        Attendance(absences=D("-1"))


def test_payroll_result_warnings_default():
    names = ["basic_salary", "ot_pay", "nd_pay", "holiday_pay", "rest_day_pay",
             "other_earnings", "total_earnings", "gross_salary", "late_deduction",
             "undertime_deduction", "absence_deduction", "sss_ee", "philhealth_ee",
             "pagibig_ee", "withholding_tax", "other_deductions", "total_deductions",
             "net_pay", "sss_er", "sss_ec", "philhealth_er", "pagibig_er"]
    p = PayrollResult(**{n: D(0) for n in names})
    assert p.warnings == ()


# ---- fix round 1 ----
@pytest.mark.parametrize("col", [
    "absence_deduction_method", "late_deduction_method", "undertime_deduction_method",
    "semi_monthly_allocation",
])
@pytest.mark.parametrize("blank", [None, "", "  "])
def test_blank_method_cells_raise(col, blank):
    with pytest.raises(ValueError) as ei:
        salary_rule_from_row(_rule_row(**{col: blank}))
    assert col in str(ei.value) and "RULE-1" in str(ei.value)


def test_missing_method_column_raises():
    row = _rule_row()
    del row["late_deduction_method"]
    with pytest.raises(ValueError, match="late_deduction_method"):
        salary_rule_from_row(row)


@pytest.mark.parametrize("blank", [None, "", " "])
def test_blank_ids_raise(blank):
    with pytest.raises(ValueError, match="employee_id"):
        employee_from_row(_emp_row(employee_id=blank))
    with pytest.raises(ValueError, match="salary_rule_id"):
        employee_from_row(_emp_row(salary_rule_id=blank))
    with pytest.raises(ValueError, match="rule_id"):
        salary_rule_from_row(_rule_row(rule_id=blank))


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "NaN", "Infinity", "1,200", "abc"])
def test_bad_numbers_raise_valueerror_naming_column(bad):
    with pytest.raises(ValueError) as ei:
        employee_from_row(_emp_row(daily_rate=bad))
    assert "daily_rate" in str(ei.value) and "EMP-0001" in str(ei.value)
    with pytest.raises(ValueError) as ei:
        salary_rule_from_row(_rule_row(ot_multiplier=bad))
    assert "ot_multiplier" in str(ei.value) and "RULE-1" in str(ei.value)


@pytest.mark.parametrize("col", [
    "working_days_per_month", "hours_per_day", "ot_multiplier", "nd_multiplier",
    "rest_day_multiplier", "regular_holiday_multiplier", "special_holiday_multiplier",
])
@pytest.mark.parametrize("blank", [None, ""])
def test_blank_numeric_rule_cells_raise(col, blank):
    with pytest.raises(ValueError, match=col):
        salary_rule_from_row(_rule_row(**{col: blank}))


def test_missing_numeric_rule_column_raises():
    row = _rule_row()
    del row["hours_per_day"]
    with pytest.raises(ValueError, match="hours_per_day"):
        salary_rule_from_row(row)


def test_invalid_pagibig_custom_raises():
    with pytest.raises(ValueError, match="pagibig_custom_ee"):
        employee_from_row(_emp_row(pagibig_custom_ee="1,200"))


def test_yes_flag_raises_naming_column():
    with pytest.raises(ValueError) as ei:
        employee_from_row(_emp_row(sss_enabled="yes"))
    assert "sss_enabled" in str(ei.value) and "EMP-0001" in str(ei.value)


def test_bad_date_names_column():
    with pytest.raises(ValueError) as ei:
        employee_from_row(_emp_row(date_hired="15/01/2024"))
    assert "date_hired" in str(ei.value) and "EMP-0001" in str(ei.value)


def test_attendance_non_finite_rejected():
    for bad in (Decimal("Infinity"), Decimal("NaN"), Decimal("-Infinity")):
        with pytest.raises(ValueError):
            Attendance(absences=bad)


def test_field_name_fallback_path():
    r = salary_rule_from_row({
        "rule_id": "R2", "working_days_per_month": "21.75", "hours_per_day": 8,
        "semi_monthly_allocation": "DAYS_BASED", "absence_method": "NONE",
        "late_method": "PER_MINUTE", "undertime_method": "PER_MINUTE",
        "ot_mult": "1.25", "nd_mult": "0.1", "rest_day_mult": "1.3",
        "regular_holiday_mult": "2", "special_holiday_mult": "1.3",
    })
    assert r.absence_method == "NONE" and r.ot_mult == Decimal("1.25")


def test_employee_schedule_field_name_fallback():
    row = _emp_row()
    del row["pay_schedule"]
    row["schedule"] = "MONTHLY"
    assert employee_from_row(row).schedule == "MONTHLY"


@pytest.mark.parametrize("col", ["working_days_per_month", "hours_per_day"])
@pytest.mark.parametrize("val", [0, -1])
def test_non_positive_divisors_rejected(col, val):
    with pytest.raises(ValueError, match=col):
        salary_rule_from_row(_rule_row(**{col: val}))


# ---- fix round 2 ----
def _msg(exc_info):
    return str(exc_info.value)


@pytest.mark.parametrize("col", ["working_days_per_month", "hours_per_day"])
def test_divisor_errors_name_rule_and_column(col):
    with pytest.raises(ValueError) as ei:
        salary_rule_from_row(_rule_row(**{col: 0}))
    assert col in _msg(ei) and "RULE-1" in _msg(ei)


@pytest.mark.parametrize("col,field", [
    ("semi_monthly_allocation", "semi_monthly_allocation"),
    ("absence_deduction_method", "absence_method"),
    ("late_deduction_method", "late_method"),
    ("undertime_deduction_method", "undertime_method"),
])
def test_rule_choice_errors_name_rule_and_field(col, field):
    with pytest.raises(ValueError) as ei:
        salary_rule_from_row(_rule_row(**{col: "WEIRD"}))
    assert field in _msg(ei) and "RULE-1" in _msg(ei)


@pytest.mark.parametrize("over,field", [
    ({"salary_type": "HOURLY"}, "salary_type"),
    ({"pay_schedule": "WEEKLY"}, "schedule"),
    ({"daily_rate": None}, "daily_rate"),
    ({"salary_type": "MONTHLY", "daily_rate": None}, "monthly_salary"),
])
def test_employee_errors_name_employee_and_field(over, field):
    with pytest.raises(ValueError) as ei:
        employee_from_row(_emp_row(**over))
    assert field in _msg(ei) and "EMP-0001" in _msg(ei)


@pytest.mark.parametrize("col", ["daily_rate", "monthly_salary", "pagibig_custom_ee"])
def test_bad_amount_not_echoed(col):
    with pytest.raises(ValueError) as ei:
        employee_from_row(_emp_row(**{col: "1,234.56x"}))
    assert col in _msg(ei) and "EMP-0001" in _msg(ei)
    assert "1,234.56x" not in _msg(ei) and "234.56" not in _msg(ei)


def test_bad_rule_number_not_echoed():
    with pytest.raises(ValueError) as ei:
        salary_rule_from_row(_rule_row(ot_multiplier="9,876.5x"))
    assert "9,876.5x" not in _msg(ei)


def test_bad_flag_and_date_not_echoed():
    with pytest.raises(ValueError) as ei:
        employee_from_row(_emp_row(sss_enabled="maybe-secret"))
    assert "maybe-secret" not in _msg(ei) and "sss_enabled" in _msg(ei)
    with pytest.raises(ValueError) as ei:
        employee_from_row(_emp_row(date_hired="not-a-date-xyz"))
    assert "not-a-date-xyz" not in _msg(ei) and "date_hired" in _msg(ei)


@pytest.mark.parametrize("bad", [0, 1.5, "1", None])
def test_attendance_non_decimal_rejected_clearly(bad):
    with pytest.raises(ValueError, match="absences.*Decimal"):
        Attendance(absences=bad)


def test_salaryrule_direct_nan_is_valueerror_with_rule_id():
    r = salary_rule_from_row(_rule_row())
    with pytest.raises(ValueError) as ei:
        SalaryRule(**{**r.__dict__, "hours_per_day": Decimal("NaN")})
    assert "hours_per_day" in _msg(ei) and "RULE-1" in _msg(ei)
    with pytest.raises(ValueError) as ei:
        SalaryRule(**{**r.__dict__, "ot_mult": Decimal("Infinity")})
    assert "ot_mult" in _msg(ei) and "RULE-1" in _msg(ei)


# ---- Task 3.5: special_holiday_hours ----
def test_special_holiday_hours_defaults_to_zero_and_follows_holiday_hours():
    from dataclasses import fields
    names = [f.name for f in fields(Attendance)]
    assert names.index("special_holiday_hours") == names.index("holiday_hours") + 1
    assert Attendance().special_holiday_hours == D(0)


def test_special_holiday_hours_negative_rejected():
    with pytest.raises(ValueError, match="special_holiday_hours"):
        Attendance(special_holiday_hours=D("-0.5"))


@pytest.mark.parametrize("bad", [Decimal("Infinity"), Decimal("NaN"), Decimal("-Infinity")])
def test_special_holiday_hours_non_finite_rejected(bad):
    with pytest.raises(ValueError, match="special_holiday_hours"):
        Attendance(special_holiday_hours=bad)


@pytest.mark.parametrize("bad", [0, 1.5, "1", None])
def test_special_holiday_hours_non_decimal_rejected(bad):
    with pytest.raises(ValueError, match="special_holiday_hours.*Decimal"):
        Attendance(special_holiday_hours=bad)
