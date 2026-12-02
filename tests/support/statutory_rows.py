"""Shared statutory table rows for tests, shaped exactly like the workbook sheets.

All rates, brackets and caps here are REFERENCE values from memory of the 2025
schedules. They are UNVERIFIED until HR checks the official SSS, PhilHealth,
Pag-IBIG and BIR tables. Money is Decimal; blank cells are None (as openpyxl
returns them).
"""
from datetime import date
from decimal import Decimal as D


def _verif(verified: bool) -> dict:
    if verified:
        return {"verified_by": "TESTER", "verified_at": date(2025, 1, 2)}
    return {"verified_by": None, "verified_at": None}


def _with_range_to(rows: list[dict]) -> list[dict]:
    """range_to = next row's range_from - 0.01; the last row stays open (blank)."""
    for current, following in zip(rows, rows[1:]):
        current["range_to"] = following["range_from"] - D("0.01")
    return rows


def sss_rows(effective_from: date = date(2025, 1, 1), verified: bool = False) -> list[dict]:
    rows = []
    for i in range(61):
        msc = D(5000 + 500 * i)
        rows.append({
            "effective_from": effective_from,
            "effective_to": None,
            "range_from": D(0) if i == 0 else msc - D(250),
            "range_to": None,
            "msc": msc,
            "ee_share": msc * D("0.05"),
            "er_share": msc * D("0.10"),
            "ec": D(10) if msc < 15000 else D(30),
            **_verif(verified),
        })
    return _with_range_to(rows)


def philhealth_rows(effective_from: date = date(2025, 1, 1), verified: bool = False) -> list[dict]:
    return [{
        "effective_from": effective_from,
        "effective_to": None,
        "rate": D("0.05"),
        "ee_split": D("0.5"),
        "floor": D(10000),
        "ceiling": D(100000),
        **_verif(verified),
    }]


def pagibig_rows(effective_from: date = date(2025, 1, 1), verified: bool = False) -> list[dict]:
    return [{
        "effective_from": effective_from,
        "effective_to": None,
        "ee_rate": D("0.02"),
        "er_rate": D("0.02"),
        "fund_salary_cap": D(10000),
        **_verif(verified),
    }]


_TAX_BRACKETS = {
    "MONTHLY": [
        (0, 0, "0"), (20833, 0, "0.15"), (33333, 2500, "0.20"),
        (66667, 10833, "0.25"), (166667, "40833.33", "0.30"),
        (666667, "200833.33", "0.35"),
    ],
    "SEMI_MONTHLY": [
        (0, 0, "0"), (10417, 0, "0.15"), (16667, 1250, "0.20"),
        (33333, "5416.67", "0.25"), (83333, "20416.67", "0.30"),
        (333333, "100416.67", "0.35"),
    ],
}


def tax_rows(effective_from: date = date(2025, 1, 1), verified: bool = False) -> list[dict]:
    rows = []
    for period_type, brackets in _TAX_BRACKETS.items():
        group = [{
            "effective_from": effective_from,
            "effective_to": None,
            "period_type": period_type,
            "range_from": D(lo),
            "range_to": None,
            "fixed_tax": D(fixed),
            "percent_over": D(pct),
            **_verif(verified),
        } for lo, fixed, pct in brackets]
        rows.extend(_with_range_to(group))
    return rows
