"""Statutory tables (SSS, PhilHealth, Pag-IBIG, withholding tax) built from sheet rows.

Every rate, bracket and cap comes from the rows; nothing is hard-coded. Rows are
the raw dicts read from the workbook. Error messages name the table and column
only, never the cell value.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from payroll.domain.models import _blank, _date, _dec


class NoTableForDate(Exception):
    """No statutory table row is in force on the requested date."""


# ---- row parsing ----------------------------------------------------------------

def _req_num(row: dict, table: str, col: str) -> Decimal:
    if _blank(row.get(col)):
        raise ValueError(f"{col} for {table}: required value is blank")
    return _dec(row[col], col, table)


def _opt_num(row: dict, table: str, col: str) -> Decimal | None:
    return None if _blank(row.get(col)) else _dec(row[col], col, table)


def _req_text(row: dict, table: str, col: str) -> str:
    if _blank(row.get(col)):
        raise ValueError(f"{col} for {table}: required value is blank")
    return str(row[col]).strip().upper()


def _dates(row: dict, table: str) -> tuple[date, date | None]:
    if _blank(row.get("effective_from")):
        raise ValueError(f"effective_from for {table}: required value is blank")
    start = _date(row["effective_from"], "effective_from", table)
    end = _date(row.get("effective_to"), "effective_to", table)
    return start, end


def row_is_verified(row: dict) -> bool:
    """Verified = non-blank verified_by AND a verified_at that parses as a date and is
    not in the future. Garbage such as "TODO" or 0 counts as unverified."""
    if _blank(row.get("verified_by")):
        return False
    at = row.get("verified_at")
    if _blank(at) or isinstance(at, bool):
        return False
    try:
        if isinstance(at, datetime):
            when = at.date()
        elif isinstance(at, date):
            when = at
        else:
            text = str(at).strip()
            try:
                when = date.fromisoformat(text)
            except ValueError:
                when = datetime.fromisoformat(text).date()
    except (ValueError, TypeError):
        return False
    return when <= date.today()


def _is_verified(rows: list[dict]) -> bool:
    return bool(rows) and all(row_is_verified(r) for r in rows)


def _in_force(items: tuple, on: date, table: str) -> tuple:
    """Rows in force on `on`; if several effective-date groups apply, the latest wins."""
    live = [i for i in items
            if i.effective_from <= on and (i.effective_to is None or on <= i.effective_to)]
    if not live:
        raise NoTableForDate(f"{table}: no row in force on {on.isoformat()}")
    latest = max(i.effective_from for i in live)
    return tuple(i for i in live if i.effective_from == latest)


def _single(group: tuple, table: str):
    """The one row of a single-row-per-date table; duplicates are ambiguous."""
    if len(group) != 1:
        raise ValueError(f"{table}: more than one row in force for the date")
    return group[0]


def _check_amount(amount: Decimal, name: str) -> None:
    if not isinstance(amount, Decimal) or not amount.is_finite():
        raise ValueError(f"{name}: amount must be a finite Decimal")
    if amount < 0:
        raise ValueError(f"{name}: amount must not be negative")


def _pick(rows: tuple, amount: Decimal, table: str):
    """Row with the greatest range_from <= amount (range_to is informational)."""
    eligible = [r for r in rows if r.range_from <= amount]
    if not eligible:
        raise NoTableForDate(f"{table}: no bracket covers the amount")
    if len({r.range_from for r in rows}) != len(rows):
        raise ValueError(f"{table}: duplicate range_from among rows in force")
    return max(eligible, key=lambda r: r.range_from)


# ---- SSS ------------------------------------------------------------------------

@dataclass(frozen=True)
class SssBracket:
    msc: Decimal
    ee_share: Decimal
    er_share: Decimal
    ec: Decimal


@dataclass(frozen=True)
class _SssRow:
    effective_from: date
    effective_to: date | None
    range_from: Decimal
    bracket: SssBracket


@dataclass(frozen=True)
class SssTable:
    rows: tuple[_SssRow, ...]
    verified: bool

    def bracket(self, base: Decimal, on: date) -> SssBracket:
        _check_amount(base, "SSS_Table base")
        return _pick(_in_force(self.rows, on, "SSS_Table"), base, "SSS_Table").bracket


def load_sss(rows: list[dict]) -> SssTable:
    t = "SSS_Table"
    parsed = []
    for r in rows:
        start, end = _dates(r, t)
        _opt_num(r, t, "range_to")
        parsed.append(_SssRow(start, end, _req_num(r, t, "range_from"), SssBracket(
            msc=_req_num(r, t, "msc"), ee_share=_req_num(r, t, "ee_share"),
            er_share=_req_num(r, t, "er_share"), ec=_req_num(r, t, "ec"))))
    return SssTable(tuple(parsed), _is_verified(rows))


# ---- PhilHealth -----------------------------------------------------------------

@dataclass(frozen=True)
class _PhilHealthRow:
    effective_from: date
    effective_to: date | None
    params: tuple[Decimal, Decimal, Decimal, Decimal]


@dataclass(frozen=True)
class PhilHealthTable:
    rows: tuple[_PhilHealthRow, ...]
    verified: bool

    def params(self, on: date) -> tuple[Decimal, Decimal, Decimal, Decimal]:
        """(rate, ee_split, floor, ceiling)."""
        return _single(_in_force(self.rows, on, "PhilHealth_Table"), "PhilHealth_Table").params


def load_philhealth(rows: list[dict]) -> PhilHealthTable:
    t = "PhilHealth_Table"
    parsed = []
    for r in rows:
        start, end = _dates(r, t)
        parsed.append(_PhilHealthRow(start, end, (
            _req_num(r, t, "rate"), _req_num(r, t, "ee_split"),
            _req_num(r, t, "floor"), _req_num(r, t, "ceiling"))))
    return PhilHealthTable(tuple(parsed), _is_verified(rows))


# ---- Pag-IBIG -------------------------------------------------------------------

@dataclass(frozen=True)
class _PagibigRow:
    effective_from: date
    effective_to: date | None
    params: tuple[Decimal, Decimal, Decimal]


@dataclass(frozen=True)
class PagibigTable:
    rows: tuple[_PagibigRow, ...]
    verified: bool

    def params(self, on: date) -> tuple[Decimal, Decimal, Decimal]:
        """(ee_rate, er_rate, fund_salary_cap)."""
        return _single(_in_force(self.rows, on, "PagIBIG_Table"), "PagIBIG_Table").params


def load_pagibig(rows: list[dict]) -> PagibigTable:
    t = "PagIBIG_Table"
    parsed = []
    for r in rows:
        start, end = _dates(r, t)
        parsed.append(_PagibigRow(start, end, (
            _req_num(r, t, "ee_rate"), _req_num(r, t, "er_rate"),
            _req_num(r, t, "fund_salary_cap"))))
    return PagibigTable(tuple(parsed), _is_verified(rows))


# ---- Withholding tax ------------------------------------------------------------

@dataclass(frozen=True)
class TaxBracket:
    range_from: Decimal
    fixed_tax: Decimal
    percent_over: Decimal


@dataclass(frozen=True)
class _TaxRow:
    effective_from: date
    effective_to: date | None
    period_type: str
    range_from: Decimal
    bracket: TaxBracket


@dataclass(frozen=True)
class TaxTable:
    rows: tuple[_TaxRow, ...]
    verified: bool

    def bracket(self, taxable: Decimal, period_type: str, on: date) -> TaxBracket:
        _check_amount(taxable, "Tax_Table taxable income")
        wanted = str(period_type).strip().upper()
        matching = tuple(r for r in self.rows if r.period_type == wanted)
        if not matching:
            raise NoTableForDate("Tax_Table: no rows for the requested period_type")
        return _pick(_in_force(matching, on, "Tax_Table"), taxable, "Tax_Table").bracket


def load_tax(rows: list[dict]) -> TaxTable:
    t = "Tax_Table"
    parsed = []
    for r in rows:
        start, end = _dates(r, t)
        _opt_num(r, t, "range_to")
        range_from = _req_num(r, t, "range_from")
        parsed.append(_TaxRow(start, end, _req_text(r, t, "period_type"), range_from,
                              TaxBracket(range_from, _req_num(r, t, "fixed_tax"),
                                         _req_num(r, t, "percent_over"))))
    return TaxTable(tuple(parsed), _is_verified(rows))


@dataclass(frozen=True)
class Tables:
    sss: SssTable
    philhealth: PhilHealthTable
    pagibig: PagibigTable
    tax: TaxTable
