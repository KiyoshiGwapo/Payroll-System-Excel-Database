"""Payroll totals for one employee and one period.

Composes salary, statutory, allocation and tax calculations. Employer shares are
reported separately and never enter total_deductions or net_pay. Rates and tables
come from the workbook (via `tables`/`rule`), never from this module.
"""
from decimal import Decimal

from payroll.domain.models import Attendance, Employee, PayrollResult, SalaryRule
from payroll.domain.money import money
from payroll.domain.period_calc import Period
from payroll.domain.salary_calc import daily_basic, monthly_basic, premium_pay, time_deductions
from payroll.domain.statutory_calc import allocate, contribution_base, statutory_for_employee
from payroll.domain.tables import Tables
from payroll.domain.tax_calc import withholding_tax

_ZERO = Decimal("0.00")
STATUTORY_FIELDS = ("sss_ee", "sss_er", "sss_ec", "philhealth_ee", "philhealth_er",
                    "pagibig_ee", "pagibig_er")


def _employed_in_period(emp: Employee, period: Period) -> bool:
    if emp.date_hired is not None and emp.date_hired > period.end:
        return False
    if emp.date_separated is not None and emp.date_separated < period.start:
        return False
    return True


def compute_payroll(emp: Employee, rule: SalaryRule, period: Period, att: Attendance,
                    other_earnings: Decimal, other_deductions: Decimal, tables: Tables,
                    already_deducted: dict[str, Decimal], *,
                    allocation_rule: str = "SPLIT_EVEN") -> PayrollResult:
    """already_deducted maps PayrollResult field names (sss_ee, sss_er, ...) to what
    OTHER payroll records already took this month; missing keys mean 0.00."""
    unknown = sorted(set(already_deducted) - set(STATUTORY_FIELDS))
    if unknown:
        raise ValueError(f"already_deducted has unknown key(s): {', '.join(map(str, unknown))}")
    other_earnings = money(other_earnings)
    other_deductions = money(other_deductions)
    warnings: list[str] = []

    if emp.salary_type == "DAILY":
        basic = daily_basic(emp, att)
    else:
        basic = monthly_basic(emp, rule, period, att)
    prem = premium_pay(emp, rule, att)
    total_earnings = (basic + prem["ot_pay"] + prem["nd_pay"] + prem["holiday_pay"]
                      + prem["rest_day_pay"] + other_earnings)
    gross = total_earnings
    td = time_deductions(emp, rule, att)
    late, under, absence = td["late_deduction"], td["undertime_deduction"], td["absence_deduction"]

    stat = {k: _ZERO for k in STATUTORY_FIELDS}
    if _employed_in_period(emp, period):
        due = statutory_for_employee(emp, contribution_base(emp, rule), tables, period.end)
        parts = {
            "sss_ee": due["sss"].ee, "sss_er": due["sss"].er, "sss_ec": due["sss"].ec,
            "philhealth_ee": due["philhealth"].ee, "philhealth_er": due["philhealth"].er,
            "pagibig_ee": due["pagibig"].ee, "pagibig_er": due["pagibig"].er,
        }
        for key, monthly_due in parts.items():
            stat[key] = allocate(monthly_due, allocation_rule, period.cutoff_no,
                                 already_deducted.get(key, _ZERO))
        employed = True
    else:
        employed = False
        warnings.append("NOT_EMPLOYED_IN_PERIOD")

    tax = _ZERO
    if employed and emp.tax_enabled:
        taxable = max(gross - late - under - absence
                      - stat["sss_ee"] - stat["philhealth_ee"] - stat["pagibig_ee"], _ZERO)
        tax = withholding_tax(taxable, period.schedule, tables.tax, period.end)

    total_deductions = (late + under + absence + stat["sss_ee"] + stat["philhealth_ee"]
                        + stat["pagibig_ee"] + tax + other_deductions)
    net = gross - total_deductions
    if net < 0:
        warnings.append("NEGATIVE_NET")

    return PayrollResult(
        basic_salary=money(basic), ot_pay=prem["ot_pay"], nd_pay=prem["nd_pay"],
        holiday_pay=prem["holiday_pay"], rest_day_pay=prem["rest_day_pay"],
        other_earnings=other_earnings, total_earnings=money(total_earnings),
        gross_salary=money(gross), late_deduction=late, undertime_deduction=under,
        absence_deduction=absence, sss_ee=stat["sss_ee"], philhealth_ee=stat["philhealth_ee"],
        pagibig_ee=stat["pagibig_ee"], withholding_tax=tax, other_deductions=other_deductions,
        total_deductions=money(total_deductions), net_pay=money(net),
        sss_er=stat["sss_er"], sss_ec=stat["sss_ec"], philhealth_er=stat["philhealth_er"],
        pagibig_er=stat["pagibig_er"], warnings=tuple(warnings),
    )
