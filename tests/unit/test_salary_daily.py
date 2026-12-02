"""Daily-paid basic pay, daily equivalent and hourly rate (Task 3.2)."""
from decimal import Decimal

import pytest

from payroll.domain.models import Attendance, Employee, SalaryRule
from payroll.domain.money import D, money
from payroll.domain.salary_calc import daily_basic, daily_equivalent, hourly_rate


def make_emp(salary_type="DAILY", daily_rate="600", monthly_salary=None, eid="E001"):
    return Employee(
        employee_id=eid,
        salary_type=salary_type,
        schedule="SEMI_MONTHLY" if salary_type == "DAILY" else "MONTHLY",
        daily_rate=D(daily_rate) if daily_rate is not None else None,
        monthly_salary=D(monthly_salary) if monthly_salary is not None else None,
        salary_rule_id="R1",
    )


def make_rule(working_days="26", hours="8"):
    return SalaryRule(
        rule_id="R1",
        working_days_per_month=D(working_days),
        hours_per_day=D(hours),
        semi_monthly_allocation="HALF",
        absence_method="DAILY_RATE",
        late_method="PER_MINUTE",
        undertime_method="PER_MINUTE",
        ot_mult=D("1.25"),
        nd_mult=D("0.10"),
        rest_day_mult=D("1.30"),
        regular_holiday_mult=D("2.00"),
        special_holiday_mult=D("1.30"),
    )


def att(**kw):
    return Attendance(**{k: D(v) for k, v in kw.items()})


def test_daily_basic_rate_times_days():
    # 600 x 11 = 6600.00
    assert daily_basic(make_emp(), att(regular_days="11")) == D("6600.00")


def test_daily_paid_leave_included():
    # 600 x (10 + 1.5) = 600 x 11.5 = 6900.00
    assert daily_basic(make_emp(), att(regular_days="10", paid_leave_days="1.5")) == D("6900.00")


def test_daily_absence_gives_no_pay():
    # absences and unpaid leave earn nothing: 600 x 8 = 4800.00 regardless
    base = daily_basic(make_emp(), att(regular_days="8"))
    with_absences = daily_basic(make_emp(), att(regular_days="8", absences="3", unpaid_leave_days="2"))
    assert base == with_absences == D("4800.00")
    # no days worked at all -> 0.00
    assert daily_basic(make_emp(), att(absences="5")) == D("0.00")


def test_daily_basic_rounds_half_up():
    # 333.33 x 2.5 = 833.325 -> 833.33 (half up; banker's rounding would give 833.32)
    assert daily_basic(make_emp(daily_rate="333.33"), att(regular_days="2.5")) == D("833.33")


def test_daily_basic_rejects_monthly_employee():
    emp = make_emp("MONTHLY", daily_rate=None, monthly_salary="26000", eid="E777")
    with pytest.raises(ValueError, match="E777") as exc:
        daily_basic(emp, att(regular_days="5"))
    assert "26000" not in str(exc.value)


def test_daily_equivalent_daily_employee_is_rate():
    assert daily_equivalent(make_emp(daily_rate="600"), make_rule()) == D("600")


def test_daily_equivalent_monthly_employee():
    # 26000 / 26 = 1000
    emp = make_emp("MONTHLY", daily_rate=None, monthly_salary="26000")
    assert daily_equivalent(emp, make_rule("26", "8")) == D("1000")


def test_hourly_rate_both_types():
    # monthly: 26000 / 26 / 8 = 1000 / 8 = 125
    emp_m = make_emp("MONTHLY", daily_rate=None, monthly_salary="26000")
    assert hourly_rate(emp_m, make_rule("26", "8")) == D("125")
    # daily: 600 / 8 = 75
    assert hourly_rate(make_emp(daily_rate="600"), make_rule("26", "8")) == D("75")


def test_non_terminating_equivalent_stays_unrounded():
    # 20000 / 21.75 = 919.5402298850574712643678161 (unrounded, many digits)
    emp = make_emp("MONTHLY", daily_rate=None, monthly_salary="20000")
    rule = make_rule("21.75", "8")
    daily = daily_equivalent(emp, rule)
    assert daily == D("20000") / D("21.75")
    assert daily != money(daily)
    assert money(daily) == D("919.54")
    # hourly = daily / 8 = 114.9425287356..., unrounded
    hourly = hourly_rate(emp, rule)
    assert hourly == daily / D("8")
    assert hourly != money(hourly)
    # rounding only at the end: money(hourly x 8) = 919.54, but
    # rounding the hourly first (114.94 x 8) would lose pay: 919.52
    assert money(hourly * D("8")) == D("919.54")
    assert money(hourly) * D("8") == D("919.52")
