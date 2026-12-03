"""Per-employee statutory options (Task 4.4). All figures are fake."""
from dataclasses import replace
from datetime import date

from support.statutory_rows import pagibig_rows, philhealth_rows, sss_rows, tax_rows

from payroll.domain.models import Employee
from payroll.domain.money import D
from payroll.domain.statutory_calc import (
    Contribution,
    pagibig_monthly,
    philhealth_monthly,
    sss_monthly,
    statutory_for_employee,
)
from payroll.domain.tables import (
    Tables,
    load_pagibig,
    load_philhealth,
    load_sss,
    load_tax,
)

ON = date(2025, 6, 30)
TABLES = Tables(load_sss(sss_rows()), load_philhealth(philhealth_rows()),
                load_pagibig(pagibig_rows()), load_tax(tax_rows()))
BASE = D("20000")
ZERO = Contribution(D("0.00"), D("0.00"), D("0.00"))

EMP = Employee(employee_id="E1", salary_type="MONTHLY", schedule="MONTHLY",
               daily_rate=None, monthly_salary=BASE, salary_rule_id="R1")


def test_no_sss_employee_has_zero_sss_both_shares():
    r = statutory_for_employee(replace(EMP, sss_enabled=False), BASE, TABLES, ON)
    assert r["sss"] == ZERO
    assert str(r["sss"].ee) == "0.00" and str(r["sss"].er) == "0.00"
    assert str(r["sss"].ec) == "0.00"


def test_no_pagibig_zero():
    r = statutory_for_employee(replace(EMP, pagibig_enabled=False,
                                       pagibig_custom_ee=D("500")), BASE, TABLES, ON)
    assert r["pagibig"] == ZERO


def test_no_philhealth_zero():
    r = statutory_for_employee(replace(EMP, philhealth_enabled=False), BASE, TABLES, ON)
    assert r["philhealth"] == ZERO


def test_all_enabled_matches_individual_calcs():
    emp = replace(EMP, pagibig_custom_ee=D("300"))
    r = statutory_for_employee(emp, BASE, TABLES, ON)
    assert set(r) == {"sss", "philhealth", "pagibig"}
    assert r["sss"] == sss_monthly(BASE, TABLES.sss, ON)
    assert r["philhealth"] == philhealth_monthly(BASE, TABLES.philhealth, ON)
    assert r["pagibig"] == pagibig_monthly(BASE, TABLES.pagibig, ON, D("300"))
    assert str(r["pagibig"].ee) == "300.00"


def test_disabling_sss_does_not_change_philhealth():
    full = statutory_for_employee(EMP, BASE, TABLES, ON)
    part = statutory_for_employee(replace(EMP, sss_enabled=False), BASE, TABLES, ON)
    assert part["philhealth"] == full["philhealth"]
    assert part["pagibig"] == full["pagibig"]
