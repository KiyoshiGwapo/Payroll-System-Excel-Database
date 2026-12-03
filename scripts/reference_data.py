"""STARTER statutory tables for seeding a new workbook.

THESE FIGURES ARE UNVERIFIED REFERENCE VALUES written from an AI's memory of the 2025
schedules. They are NOT official. They are always seeded as UNVERIFIED (blank
verified_by / verified_at). HR must check every row against the official SSS, PhilHealth,
Pag-IBIG and BIR circulars and correct the workbook before payroll can be finalized.
Production code never reads this file; it only reads the workbook.
"""
from datetime import date
from decimal import Decimal as D

EFFECTIVE_FROM = date(2025, 1, 1)

UNVERIFIED_NOTICE = (
    "NOTE: every statutory and tax figure seeded here is an UNVERIFIED reference value.\n"
    "HR must check each row against the official SSS, PhilHealth, Pag-IBIG and BIR\n"
    "circulars, fix any differences in the workbook, and then tick 'verified' in Settings.\n"
    "Payroll cannot be finalized until that is done."
)


def _unverified() -> dict:
    return {"verified_by": None, "verified_at": None}


def sss_rows() -> list[dict]:
    rows = []
    for i in range(61):
        msc = D(5000 + 500 * i)
        rows.append({
            "effective_from": EFFECTIVE_FROM, "effective_to": None,
            "range_from": D(0) if i == 0 else msc - D(250), "range_to": None, "msc": msc,
            "ee_share": msc * D("0.05"), "er_share": msc * D("0.10"),
            "ec": D(10) if msc < 15000 else D(30), **_unverified(),
        })
    for cur, nxt in zip(rows, rows[1:]):
        cur["range_to"] = nxt["range_from"] - D("0.01")
    return rows


def philhealth_rows() -> list[dict]:
    return [{"effective_from": EFFECTIVE_FROM, "effective_to": None, "rate": D("0.05"),
             "ee_split": D("0.5"), "floor": D(10000), "ceiling": D(100000), **_unverified()}]


def pagibig_rows() -> list[dict]:
    return [{"effective_from": EFFECTIVE_FROM, "effective_to": None, "ee_rate": D("0.02"),
             "er_rate": D("0.02"), "fund_salary_cap": D(10000), **_unverified()}]


_TAX = {
    "MONTHLY": [(0, 0, "0"), (20833, 0, "0.15"), (33333, 2500, "0.20"), (66667, 10833, "0.25"),
                (166667, "40833.33", "0.30"), (666667, "200833.33", "0.35")],
    "SEMI_MONTHLY": [(0, 0, "0"), (10417, 0, "0.15"), (16667, 1250, "0.20"),
                     (33333, "5416.67", "0.25"), (83333, "20416.67", "0.30"),
                     (333333, "100416.67", "0.35")],
}


def tax_rows() -> list[dict]:
    rows = []
    for ptype, brackets in _TAX.items():
        group = [{"effective_from": EFFECTIVE_FROM, "effective_to": None, "period_type": ptype,
                  "range_from": D(lo), "range_to": None, "fixed_tax": D(fixed),
                  "percent_over": D(pct), **_unverified()} for lo, fixed, pct in brackets]
        for cur, nxt in zip(group, group[1:]):
            cur["range_to"] = nxt["range_from"] - D("0.01")
        rows.extend(group)
    return rows


def salary_rules() -> list[dict]:
    common = {
        "working_days_per_month": 26, "hours_per_day": 8, "semi_monthly_allocation": "HALF",
        "absence_deduction_method": "DAILY_RATE", "late_deduction_method": "PER_MINUTE",
        "undertime_deduction_method": "PER_MINUTE", "ot_multiplier": "1.25",
        "nd_multiplier": "0.10", "rest_day_multiplier": "1.30",
        "regular_holiday_multiplier": "2.00", "special_holiday_multiplier": "1.30",
        "notes": "Starter rule. HR must confirm against company policy.", **_unverified(),
    }
    return [
        {"rule_id": "RULE-MONTHLY", "rule_name": "Standard monthly-paid", "salary_type": "MONTHLY", **common},
        {"rule_id": "RULE-DAILY", "rule_name": "Standard daily-paid", "salary_type": "DAILY", **common},
    ]


def default_settings() -> list[dict]:
    return [
        {"key": "company_name", "value": "Company Name", "description": "Printed on payslips"},
        {"key": "segregation_of_duties", "value": "true",
         "description": "The person who prepared a payroll cannot finalize it"},
        {"key": "statutory_allocation_rule", "value": "SPLIT_EVEN",
         "description": "SPLIT_EVEN, FIRST_CUTOFF or SECOND_CUTOFF"},
    ]
