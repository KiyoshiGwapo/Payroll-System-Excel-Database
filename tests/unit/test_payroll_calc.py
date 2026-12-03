"""Payroll totals (Task 4.6). Expected values hand-calculated; all figures are fake.

Rule R1: 26 working days, 8 h/day, HALF allocation, per-minute late/undertime,
DAILY_RATE absence, OT 1.25, ND 0.10, rest day 1.30, regular holiday 2.00, special 1.30.
"""
from dataclasses import replace
from datetime import date

import pytest

from support.statutory_rows import pagibig_rows, philhealth_rows, sss_rows, tax_rows

from payroll.domain.models import Attendance, Employee, SalaryRule
from payroll.domain.money import D
from payroll.domain.payroll_calc import compute_payroll
from payroll.domain.period_calc import monthly_period, semi_monthly_periods
from payroll.domain.tables import Tables, load_pagibig, load_philhealth, load_sss, load_tax

TABLES = Tables(load_sss(sss_rows()), load_philhealth(philhealth_rows()),
                load_pagibig(pagibig_rows()), load_tax(tax_rows()))
RULE = SalaryRule("R1", D("26"), D("8"), "HALF", "DAILY_RATE", "PER_MINUTE", "PER_MINUTE",
                  D("1.25"), D("0.10"), D("1.30"), D("2.00"), D("1.30"))
JUNE_A, JUNE_B = semi_monthly_periods(2025, 6)
JUNE_M = monthly_period(2025, 6)
Z = {}


def fields_of(r):
    return {k: (str(v) if k != "warnings" else v) for k, v in vars(r).items()}


def test_daily_employee_full_payslip():
    emp = Employee("D1", "DAILY", "SEMI_MONTHLY", D("800"), None, "R1")
    att = Attendance(regular_days=D("11"), paid_leave_days=D("1"), ot_hours=D("4"),
                     nd_hours=D("8"), holiday_hours=D("8"), special_holiday_hours=D("4"),
                     rest_day_hours=D("8"), late_minutes=D("30"), undertime_minutes=D("60"))
    r = compute_payroll(emp, RULE, JUNE_A, att, D("300"), D("200"), TABLES, Z)
    assert fields_of(r) == {
        "basic_salary": "9600.00", "ot_pay": "500.00", "nd_pay": "80.00",
        "holiday_pay": "2120.00", "rest_day_pay": "1040.00", "other_earnings": "300.00",
        "total_earnings": "13640.00", "gross_salary": "13640.00",
        "late_deduction": "50.00", "undertime_deduction": "100.00",
        "absence_deduction": "0.00", "sss_ee": "525.00", "philhealth_ee": "260.00",
        "pagibig_ee": "100.00", "withholding_tax": "328.20", "other_deductions": "200.00",
        "total_deductions": "1563.20", "net_pay": "12076.80",
        "sss_er": "1050.00", "sss_ec": "15.00", "philhealth_er": "260.00",
        "pagibig_er": "100.00", "warnings": (),
    }


def test_monthly_employee_full_payslip():
    emp = Employee("M1", "MONTHLY", "MONTHLY", None, D("26000"), "R1")
    att = Attendance(absences=D("1"), unpaid_leave_days=D("0.5"), ot_hours=D("2"),
                     nd_hours=D("4"), holiday_hours=D("8"), rest_day_hours=D("8"),
                     late_minutes=D("60"), undertime_minutes=D("30"))
    r = compute_payroll(emp, RULE, JUNE_M, att, D("500"), D("1000"), TABLES, Z)
    assert fields_of(r) == {
        "basic_salary": "26000.00", "ot_pay": "312.50", "nd_pay": "50.00",
        "holiday_pay": "2000.00", "rest_day_pay": "1300.00", "other_earnings": "500.00",
        "total_earnings": "30162.50", "gross_salary": "30162.50",
        "late_deduction": "125.00", "undertime_deduction": "62.50",
        "absence_deduction": "1500.00", "sss_ee": "1300.00", "philhealth_ee": "650.00",
        "pagibig_ee": "200.00", "withholding_tax": "823.80", "other_deductions": "1000.00",
        "total_deductions": "5661.30", "net_pay": "24501.20",
        "sss_er": "2600.00", "sss_ec": "30.00", "philhealth_er": "650.00",
        "pagibig_er": "200.00", "warnings": (),
    }


def test_employer_shares_not_in_net():
    emp = Employee("M1", "MONTHLY", "MONTHLY", None, D("26000"), "R1")
    r = compute_payroll(emp, RULE, JUNE_M, Attendance(), D("0"), D("0"), TABLES, Z)
    # EE only: 1300 + 650 + 200 + tax (23850 - 20833) x 0.15 = 452.55
    assert str(r.total_deductions) == "2602.55"
    assert str(r.net_pay) == "23397.45"
    assert (str(r.sss_er), str(r.sss_ec), str(r.philhealth_er), str(r.pagibig_er)) == (
        "2600.00", "30.00", "650.00", "200.00")


def test_negative_net_warns_not_clamps():
    emp = Employee("M2", "MONTHLY", "MONTHLY", None, D("10000"), "R1")
    r = compute_payroll(emp, RULE, JUNE_M, Attendance(absences=D("26")), D("0"), D("0"),
                        TABLES, Z)
    # absence 10000; SSS 500 + PH 250 + Pag-IBIG 200; taxable floors at 0 -> tax 0.00
    assert str(r.absence_deduction) == "10000.00"
    assert str(r.withholding_tax) == "0.00"
    assert str(r.total_deductions) == "10950.00"
    assert str(r.net_pay) == "-950.00"
    assert "NEGATIVE_NET" in r.warnings


def test_tax_disabled_zero_tax():
    emp = Employee("M1", "MONTHLY", "MONTHLY", None, D("26000"), "R1", tax_enabled=False)
    r = compute_payroll(emp, RULE, JUNE_M, Attendance(), D("0"), D("0"), TABLES, Z)
    assert str(r.withholding_tax) == "0.00"
    assert str(r.total_deductions) == "2150.00"
    assert str(r.net_pay) == "23850.00"
    assert r.warnings == ()


def test_cutoff2_sss_not_double_deducted():
    emp = Employee("S1", "MONTHLY", "SEMI_MONTHLY", None, D("20000"), "R1")
    done = {"sss_ee": D("1000.00"), "sss_er": D("2000.00"), "sss_ec": D("30.00")}
    r = compute_payroll(emp, RULE, JUNE_B, Attendance(), D("0"), D("0"), TABLES, done)
    # SSS fully taken already; PH 1000 premium -> 250/250 now; Pag-IBIG 200 -> 100/100
    assert (str(r.sss_ee), str(r.sss_er), str(r.sss_ec)) == ("0.00", "0.00", "0.00")
    assert (str(r.philhealth_ee), str(r.philhealth_er)) == ("250.00", "250.00")
    assert (str(r.pagibig_ee), str(r.pagibig_er)) == ("100.00", "100.00")
    # taxable 10000 - 250 - 100 = 9650, below first taxed bracket
    assert str(r.withholding_tax) == "0.00"
    assert str(r.net_pay) == "9650.00"


def test_cutoff2_partial_already_deducted():
    emp = Employee("S1", "MONTHLY", "SEMI_MONTHLY", None, D("20000"), "R1")
    done = {"sss_ee": D("700.00"), "sss_er": D("1500.00"), "sss_ec": D("30.00")}
    r = compute_payroll(emp, RULE, JUNE_B, Attendance(), D("0"), D("0"), TABLES, done)
    # target 500 each (ee, er), remaining 300 / 500; ec remaining 0
    assert (str(r.sss_ee), str(r.sss_er), str(r.sss_ec)) == ("300.00", "500.00", "0.00")
    # taxable 10000 - 300 - 250 - 100 = 9350 -> no tax
    assert str(r.net_pay) == "9350.00"


def test_not_employed_in_period():
    emp = Employee("M3", "MONTHLY", "MONTHLY", None, D("26000"), "R1",
                   date_hired=date(2025, 7, 1))
    r = compute_payroll(emp, RULE, JUNE_M, Attendance(), D("0"), D("0"), TABLES, Z)
    assert "NOT_EMPLOYED_IN_PERIOD" in r.warnings
    for name in ("basic_salary", "gross_salary", "sss_ee", "sss_er", "sss_ec",
                 "philhealth_ee", "philhealth_er", "pagibig_ee", "pagibig_er",
                 "withholding_tax", "total_deductions", "net_pay"):
        assert str(getattr(r, name)) == "0.00"
    gone = replace(emp, date_hired=None, date_separated=date(2025, 5, 31))
    r2 = compute_payroll(gone, RULE, JUNE_M, Attendance(), D("0"), D("0"), TABLES, Z)
    assert "NOT_EMPLOYED_IN_PERIOD" in r2.warnings
    assert str(r2.sss_ee) == "0.00"


def test_unknown_already_deducted_key_rejected():
    emp = Employee("E1", "DAILY", "SEMI_MONTHLY", D("1000"), None, "R1")
    att = Attendance(regular_days=D("10"))
    with pytest.raises(ValueError) as exc:
        compute_payroll(emp, RULE, JUNE_B, att, D(0), D(0), TABLES, {"sss_eee": D("5")})
    assert "5" not in str(exc.value).replace("sss_eee", "")
    with pytest.raises(ValueError):
        compute_payroll(emp, RULE, JUNE_B, att, D(0), D(0), TABLES, {"net_pay": D("1")})
