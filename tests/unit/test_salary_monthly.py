"""Monthly-paid allocation and hire/separation proration (Task 3.3)."""
from dataclasses import replace
from datetime import date

import pytest

from payroll.domain.models import Attendance, Employee, SalaryRule
from payroll.domain.money import D
from payroll.domain.period_calc import monthly_period, semi_monthly_periods
from payroll.domain.salary_calc import monthly_basic


def make_emp(monthly="30000", schedule="SEMI_MONTHLY", eid="E100", **kw):
    return Employee(
        employee_id=eid,
        salary_type="MONTHLY",
        schedule=schedule,
        daily_rate=None,
        monthly_salary=D(monthly),
        salary_rule_id="R1",
        **kw,
    )


def make_rule(allocation="HALF", absence="DAILY_RATE"):
    return SalaryRule(
        rule_id="R1",
        working_days_per_month=D("26"),
        hours_per_day=D("8"),
        semi_monthly_allocation=allocation,
        absence_method=absence,
        late_method="PER_MINUTE",
        undertime_method="PER_MINUTE",
        ot_mult=D("1.25"),
        nd_mult=D("0.10"),
        rest_day_mult=D("1.30"),
        regular_holiday_mult=D("2.00"),
        special_holiday_mult=D("1.30"),
    )


ATT = Attendance()


def test_half_allocation():
    # 30,000 / 2 = 15,000.00 for each cutoff.
    c1, c2 = semi_monthly_periods(2026, 12)
    emp, rule = make_emp("30000"), make_rule("HALF")
    assert monthly_basic(emp, rule, c1, ATT) == D("15000.00")
    assert monthly_basic(emp, rule, c2, ATT) == D("15000.00")


def test_monthly_schedule_full_salary():
    emp = make_emp("27500", schedule="MONTHLY")
    assert monthly_basic(emp, make_rule(), monthly_period(2026, 12), ATT) == D("27500.00")


def test_days_based_allocation():
    # Dec 2026 has 31 days: 31,000 * 15/31 = 15,000.00 ; 31,000 * 16/31 = 16,000.00
    c1, c2 = semi_monthly_periods(2026, 12)
    emp, rule = make_emp("31000"), make_rule("DAYS_BASED")
    assert monthly_basic(emp, rule, c1, ATT) == D("15000.00")
    assert monthly_basic(emp, rule, c2, ATT) == D("16000.00")
    # Feb 2027 has 28 days: 30,000 * 15/28 = 16,071.4285.. -> 16,071.43
    #                       30,000 * 13/28 = 13,928.5714.. -> 13,928.57
    f1, f2 = semi_monthly_periods(2027, 2)
    emp = make_emp("30000")
    assert monthly_basic(emp, rule, f1, ATT) == D("16071.43")
    assert monthly_basic(emp, rule, f2, ATT) == D("13928.57")


def test_two_rules_give_different_results():
    # Cutoff 2 of Feb 2027: HALF = 15,000.00 ; DAYS_BASED = 13,928.57
    _, c2 = semi_monthly_periods(2027, 2)
    emp = make_emp("30000")
    half = monthly_basic(emp, make_rule("HALF"), c2, ATT)
    days = monthly_basic(emp, make_rule("DAYS_BASED"), c2, ATT)
    assert half == D("15000.00")
    assert days == D("13928.57")
    assert half != days


def test_unpaid_leave_not_subtracted_from_basic():
    # Absences / unpaid leave come through time_deductions (Task 3.4), not here.
    c1, _ = semi_monthly_periods(2026, 12)
    emp, rule = make_emp("30000"), make_rule("HALF")
    att = Attendance(absences=D("2"), unpaid_leave_days=D("1.5"))
    assert monthly_basic(emp, rule, c1, att) == D("15000.00")


def test_hired_mid_cutoff_prorated():
    # Hired the 8th; cutoff 1 allocation 31,000/2 = 15,500; active days 8..15 = 8 of 15
    # 15,500 * 8 / 15 = 8,266.666.. -> 8,266.67
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_hired=date(2026, 12, 8))
    assert monthly_basic(emp, make_rule("HALF"), c1, ATT) == D("8266.67")


def test_separated_mid_cutoff_prorated():
    # Separated on the 11th; active days 1..11 = 11 of 15; 15,500 * 11 / 15 = 11,366.666.. -> 11,366.67
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_separated=date(2026, 12, 11))
    assert monthly_basic(emp, make_rule("HALF"), c1, ATT) == D("11366.67")


def test_hired_after_period_pays_zero():
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_hired=date(2026, 12, 16))
    assert monthly_basic(emp, make_rule(), c1, ATT) == D("0.00")


def test_separated_before_period_pays_zero():
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_separated=date(2026, 11, 30))
    assert monthly_basic(emp, make_rule(), c1, ATT) == D("0.00")


def test_monthly_period_hired_mid_month_prorated():
    # Hired Dec 12: active 12..31 = 20 of 31 days; 31,000 * 20 / 31 = 20,000.00
    emp = make_emp("31000", schedule="MONTHLY", date_hired=date(2026, 12, 12))
    assert monthly_basic(emp, make_rule(), monthly_period(2026, 12), ATT) == D("20000.00")


def test_rejects_daily_employee():
    emp = Employee(
        employee_id="E777", salary_type="DAILY", schedule="SEMI_MONTHLY",
        daily_rate=D("600"), monthly_salary=None, salary_rule_id="R1",
    )
    c1, _ = semi_monthly_periods(2026, 12)
    with pytest.raises(ValueError, match="E777"):
        monthly_basic(emp, make_rule(), c1, ATT)


def test_rejects_schedule_mismatch():
    emp = make_emp("30000", schedule="SEMI_MONTHLY", eid="E555")
    with pytest.raises(ValueError, match="E555"):
        monthly_basic(emp, make_rule(), monthly_period(2026, 12), ATT)
    emp2 = replace(emp, schedule="MONTHLY", employee_id="E556")
    c1, _ = semi_monthly_periods(2026, 12)
    with pytest.raises(ValueError, match="E556"):
        monthly_basic(emp2, make_rule(), c1, ATT)


# ---- Task 3.5: proration boundaries (calendar days, inclusive) ----
# Dec 2026 cutoff 1 = Dec 1..15 (15 days); salary 31,000 -> HALF allocation 15,500.
def test_hired_on_cutoff_last_day_is_one_of_fifteen():
    # 15,500 x 1 / 15 = 1,033.333.. -> 1,033.33
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_hired=date(2026, 12, 15))
    assert monthly_basic(emp, make_rule("HALF"), c1, ATT) == D("1033.33")


def test_hired_on_cutoff_first_day_is_full():
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_hired=date(2026, 12, 1))
    assert monthly_basic(emp, make_rule("HALF"), c1, ATT) == D("15500.00")


def test_separated_on_cutoff_first_day_is_one_of_fifteen():
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_separated=date(2026, 12, 1))
    assert monthly_basic(emp, make_rule("HALF"), c1, ATT) == D("1033.33")


def test_separated_on_cutoff_last_day_is_full():
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_separated=date(2026, 12, 15))
    assert monthly_basic(emp, make_rule("HALF"), c1, ATT) == D("15500.00")


def test_hired_and_separated_inside_one_cutoff():
    # Dec 4..10 = 7 days of 15; 15,500 x 7 / 15 = 7,233.333.. -> 7,233.33
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_hired=date(2026, 12, 4), date_separated=date(2026, 12, 10))
    assert monthly_basic(emp, make_rule("HALF"), c1, ATT) == D("7233.33")


def test_hired_before_period_no_separation_is_full():
    c1, _ = semi_monthly_periods(2026, 12)
    emp = make_emp("31000", date_hired=date(2020, 3, 17))
    assert monthly_basic(emp, make_rule("HALF"), c1, ATT) == D("15500.00")


def test_zero_results_render_as_0_00():
    c1, _ = semi_monthly_periods(2026, 12)
    after = make_emp("31000", date_hired=date(2026, 12, 16))
    before = make_emp("31000", date_separated=date(2026, 11, 30))
    for emp in (after, before):
        assert str(monthly_basic(emp, make_rule("HALF"), c1, ATT)) == "0.00"


def test_days_based_thirty_day_month_april_2026():
    # April has 30 days: 31,000 x 15/30 = 15,500.00 for both cutoffs (cutoff 2 = Apr 16..30 = 15 days)
    c1, c2 = semi_monthly_periods(2026, 4)
    emp, rule = make_emp("31000"), make_rule("DAYS_BASED")
    assert monthly_basic(emp, rule, c1, ATT) == D("15500.00")
    assert monthly_basic(emp, rule, c2, ATT) == D("15500.00")


def test_days_based_leap_february_2028():
    # Feb 2028 has 29 days. 31,000 x 15/29 = 16,034.4827.. -> 16,034.48
    #                       31,000 x 14/29 = 14,965.5172.. -> 14,965.52
    c1, c2 = semi_monthly_periods(2028, 2)
    emp, rule = make_emp("31000"), make_rule("DAYS_BASED")
    assert monthly_basic(emp, rule, c1, ATT) == D("16034.48")
    assert monthly_basic(emp, rule, c2, ATT) == D("14965.52")


def test_monthly_period_hired_on_last_day_of_month():
    # Dec 31 only: 1 of 31 days; 31,000 x 1 / 31 = 1,000.00
    emp = make_emp("31000", schedule="MONTHLY", date_hired=date(2026, 12, 31))
    assert monthly_basic(emp, make_rule(), monthly_period(2026, 12), ATT) == D("1000.00")
