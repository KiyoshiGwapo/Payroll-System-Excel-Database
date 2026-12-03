"""Statutory table models and loaders (Task 4.1)."""
from datetime import date, datetime
from decimal import Decimal as D

import pytest

from payroll.domain.tables import (
    NoTableForDate, PagibigTable, PhilHealthTable, SssTable, TaxTable, Tables,
    load_pagibig, load_philhealth, load_sss, load_tax,
)
from support.statutory_rows import pagibig_rows, philhealth_rows, sss_rows, tax_rows

ON = date(2025, 6, 15)


# ---- effective-date selection -------------------------------------------------

def _two_group_philhealth():
    old = philhealth_rows(effective_from=date(2024, 1, 1))
    old[0]["effective_to"] = date(2024, 12, 31)
    old[0]["rate"] = D("0.04")
    new = philhealth_rows(effective_from=date(2025, 1, 1))  # open ended, rate 0.05
    return old + new


def test_effective_date_selects_row():
    table = load_philhealth(_two_group_philhealth())
    assert table.params(date(2024, 6, 1))[0] == D("0.04")   # only the old group in force
    assert table.params(date(2025, 6, 1))[0] == D("0.05")   # only the new group in force
    # Boundaries inclusive on both ends: old ends 2024-12-31, new starts 2025-01-01.
    assert table.params(date(2024, 1, 1))[0] == D("0.04")
    assert table.params(date(2024, 12, 31))[0] == D("0.04")
    assert table.params(date(2025, 1, 1))[0] == D("0.05")


def test_overlapping_groups_use_latest_effective_from():
    old = philhealth_rows(effective_from=date(2024, 1, 1))  # open ended, rate 0.04
    old[0]["rate"] = D("0.04")
    new = philhealth_rows(effective_from=date(2025, 1, 1))
    table = load_philhealth(old + new)
    assert table.params(date(2025, 3, 1))[0] == D("0.05")
    assert table.params(date(2024, 3, 1))[0] == D("0.04")


def test_no_row_raises():
    table = load_philhealth(_two_group_philhealth())
    with pytest.raises(NoTableForDate):
        table.params(date(2023, 12, 31))  # before any group starts


def test_no_row_after_closed_group_raises():
    rows = philhealth_rows(effective_from=date(2024, 1, 1))
    rows[0]["effective_to"] = date(2024, 12, 31)
    with pytest.raises(NoTableForDate):
        load_philhealth(rows).params(date(2025, 1, 1))


def test_empty_table_raises_no_table():
    with pytest.raises(NoTableForDate):
        load_pagibig([]).params(ON)


def test_each_table_raises_for_date_before_effective():
    early = date(2024, 12, 31)
    with pytest.raises(NoTableForDate):
        load_sss(sss_rows()).bracket(D(20000), early)
    with pytest.raises(NoTableForDate):
        load_tax(tax_rows()).bracket(D(20000), "MONTHLY", early)
    with pytest.raises(NoTableForDate):
        load_pagibig(pagibig_rows()).params(early)


# ---- verified flag ------------------------------------------------------------

def test_unverified_table_flagged():
    assert load_sss(sss_rows()).verified is False
    assert load_sss(sss_rows(verified=True)).verified is True
    assert load_philhealth(philhealth_rows(verified=True)).verified is True
    assert load_pagibig(pagibig_rows(verified=True)).verified is True
    assert load_tax(tax_rows(verified=True)).verified is True


def test_one_row_missing_verification_flags_table():
    rows = sss_rows(verified=True)
    rows[30]["verified_by"] = None
    assert load_sss(rows).verified is False
    rows = sss_rows(verified=True)
    rows[30]["verified_at"] = "  "
    assert load_sss(rows).verified is False


# ---- SSS bracket lookup -------------------------------------------------------
# Fixture: row 0 MSC 5000 from 0; row i>=1 MSC = 5000+500i from MSC-250.
# ee = MSC*0.05, er = MSC*0.10, ec = 10 if MSC<15000 else 30.

@pytest.mark.parametrize("base, msc, ee, er, ec", [
    # 0 -> row 0: MSC 5000; ee 250; er 500; ec 10
    ("0", "5000", "250", "500", "10"),
    # 5249.99 -> still row 0 (row 0 range_to is 5249.99)
    ("5249.99", "5000", "250", "500", "10"),
    # 5250 -> row 1: MSC 5500; ee 275; er 550; ec 10
    ("5250", "5500", "275", "550", "10"),
    # 20000: MSC 20000 starts at 19750; ee 1000; er 2000; ec 30
    ("20000", "20000", "1000", "2000", "30"),
    # 34749.99 -> MSC 34500 (starts 34250); ee 1725; er 3450; ec 30
    ("34749.99", "34500", "1725", "3450", "30"),
    # 35000 -> MSC 35000 (starts 34750); ee 1750; er 3500; ec 30
    ("35000", "35000", "1750", "3500", "30"),
    # 250000 -> last (open) row, MSC 35000
    ("250000", "35000", "1750", "3500", "30"),
])
def test_sss_bracket(base, msc, ee, er, ec):
    b = load_sss(sss_rows()).bracket(D(base), ON)
    assert (b.msc, b.ee_share, b.er_share, b.ec) == (D(msc), D(ee), D(er), D(ec))


def test_sss_gap_is_not_an_error():
    table = load_sss(sss_rows())
    # Row 0 range_to is 5249.99 and row 1 starts at 5250; 5249.995 sits in the gap.
    assert table.bracket(D("5249.995"), ON).msc == D(5000)
    assert table.bracket(D("5250"), ON).msc == D(5500)


def test_sss_negative_base_raises():
    with pytest.raises(ValueError):
        load_sss(sss_rows()).bracket(D("-0.01"), ON)


def test_sss_ec_threshold_in_fixture():
    table = load_sss(sss_rows())
    assert table.bracket(D("14749.99"), ON).ec == D(10)   # MSC 14500 (< 15000)
    assert table.bracket(D("14750"), ON).ec == D(30)      # MSC 15000


# ---- tax bracket lookup -------------------------------------------------------

@pytest.mark.parametrize("taxable, period, lo, fixed, pct", [
    ("0", "MONTHLY", "0", "0", "0"),
    ("20832.99", "MONTHLY", "0", "0", "0"),
    ("20833", "MONTHLY", "20833", "0", "0.15"),
    ("50000", "MONTHLY", "33333", "2500", "0.20"),
    ("700000", "MONTHLY", "666667", "200833.33", "0.35"),
    ("10416.99", "SEMI_MONTHLY", "0", "0", "0"),
    ("10417", "SEMI_MONTHLY", "10417", "0", "0.15"),
    ("20000", "SEMI_MONTHLY", "16667", "1250", "0.20"),
    ("400000", "SEMI_MONTHLY", "333333", "100416.67", "0.35"),
])
def test_tax_bracket_by_period_type(taxable, period, lo, fixed, pct):
    b = load_tax(tax_rows()).bracket(D(taxable), period, ON)
    assert (b.range_from, b.fixed_tax, b.percent_over) == (D(lo), D(fixed), D(pct))


def test_tax_period_type_filters_rows():
    table = load_tax(tax_rows())
    # 20000 is in the 0.20 semi-monthly bracket but still in the 0% monthly bracket.
    assert table.bracket(D(20000), "MONTHLY", ON).percent_over == D(0)
    assert table.bracket(D(20000), "SEMI_MONTHLY", ON).percent_over == D("0.20")


def test_tax_negative_or_unknown_period():
    table = load_tax(tax_rows())
    with pytest.raises(ValueError):
        table.bracket(D(-1), "MONTHLY", ON)
    with pytest.raises(NoTableForDate):
        table.bracket(D(100), "WEEKLY", ON)


# ---- PhilHealth / Pag-IBIG params ---------------------------------------------

def test_philhealth_params():
    assert load_philhealth(philhealth_rows()).params(ON) == (
        D("0.05"), D("0.5"), D(10000), D(100000))


def test_pagibig_params():
    assert load_pagibig(pagibig_rows()).params(ON) == (D("0.02"), D("0.02"), D(10000))


# ---- strict parsing -----------------------------------------------------------

@pytest.mark.parametrize("bad", [None, "", "   ", "abc"])
def test_blank_or_garbage_cell_names_table_and_column(bad):
    rows = philhealth_rows()
    rows[0]["rate"] = bad
    with pytest.raises(ValueError) as exc:
        load_philhealth(rows)
    assert "PhilHealth_Table" in str(exc.value)
    assert "rate" in str(exc.value)
    if isinstance(bad, str) and bad.strip():
        assert bad not in str(exc.value)


def test_garbage_salary_amount_not_echoed():
    rows = sss_rows()
    rows[3]["ee_share"] = "98765x"
    with pytest.raises(ValueError) as exc:
        load_sss(rows)
    assert "SSS_Table" in str(exc.value) and "ee_share" in str(exc.value)
    assert "98765" not in str(exc.value)


def test_missing_required_columns_and_dates_raise():
    rows = tax_rows()
    rows[0]["period_type"] = None
    with pytest.raises(ValueError, match="period_type for Tax_Table"):
        load_tax(rows)
    rows = pagibig_rows()
    rows[0]["effective_from"] = None
    with pytest.raises(ValueError, match="effective_from for PagIBIG_Table"):
        load_pagibig(rows)
    rows = pagibig_rows()
    rows[0]["effective_to"] = "not-a-date"
    with pytest.raises(ValueError, match="effective_to for PagIBIG_Table"):
        load_pagibig(rows)


def test_numbers_float_int_str_load_identically():
    results = []
    for value in (0.05, "0.05", D("0.05")):
        rows = philhealth_rows()
        rows[0]["rate"] = value
        results.append(load_philhealth(rows).params(ON)[0])
    assert results == [D("0.05")] * 3
    rows = philhealth_rows()
    rows[0]["floor"], rows[0]["ceiling"] = 10000, 100000.0
    assert load_philhealth(rows).params(ON)[2:] == (D(10000), D(100000))


def test_datetime_cells_become_dates():
    rows = philhealth_rows()
    rows[0]["effective_from"] = datetime(2025, 1, 1)
    rows[0]["effective_to"] = datetime(2025, 12, 31)
    table = load_philhealth(rows)
    assert table.params(date(2025, 12, 31))[0] == D("0.05")
    with pytest.raises(NoTableForDate):
        table.params(date(2026, 1, 1))


def test_tables_dataclass_holds_four():
    tables = Tables(
        sss=load_sss(sss_rows()), philhealth=load_philhealth(philhealth_rows()),
        pagibig=load_pagibig(pagibig_rows()), tax=load_tax(tax_rows()))
    assert isinstance(tables.sss, SssTable)
    assert isinstance(tables.philhealth, PhilHealthTable)
    assert isinstance(tables.pagibig, PagibigTable)
    assert isinstance(tables.tax, TaxTable)
    with pytest.raises(Exception):
        tables.sss = None  # frozen


# ---- ambiguous in-force rows (fix round 1) ---------------------------------------

def test_philhealth_duplicate_group_row_raises():
    rows = philhealth_rows() + philhealth_rows()
    rows[1]["rate"] = D("0.07")
    with pytest.raises(ValueError, match="PhilHealth_Table") as exc:
        load_philhealth(rows).params(ON)
    assert "0.07" not in str(exc.value)


def test_pagibig_duplicate_group_row_raises():
    rows = pagibig_rows() + pagibig_rows()
    rows[1]["ee_rate"] = D("0.03")
    with pytest.raises(ValueError, match="PagIBIG_Table") as exc:
        load_pagibig(rows).params(ON)
    assert "0.03" not in str(exc.value)


def test_sss_duplicate_range_from_in_force_raises():
    rows = sss_rows()
    dup = dict(rows[5])
    dup["msc"] = D(99999)
    with pytest.raises(ValueError, match="SSS_Table") as exc:
        load_sss(rows + [dup]).bracket(D(7500), ON)  # row 5 starts at 7250
    assert "99999" not in str(exc.value)


def test_tax_duplicate_range_from_same_period_type_raises():
    rows = tax_rows()
    dup = dict(rows[1])
    dup["fixed_tax"] = D(77777)
    with pytest.raises(ValueError, match="Tax_Table") as exc:
        load_tax(rows + [dup]).bracket(D(25000), "MONTHLY", ON)
    assert "77777" not in str(exc.value)


def test_tax_same_range_from_in_different_period_types_is_legal():
    # MONTHLY and SEMI_MONTHLY both have a bracket starting at 0.
    b = load_tax(tax_rows()).bracket(D(0), "MONTHLY", ON)
    assert b.range_from == D(0)
    assert load_tax(tax_rows()).bracket(D(0), "SEMI_MONTHLY", ON).range_from == D(0)


def test_duplicate_range_from_in_older_group_does_not_block():
    old = sss_rows(effective_from=date(2024, 1, 1))
    for r in old:
        r["effective_to"] = date(2024, 12, 31)
    old = old + [dict(old[5])]  # duplicate, but no longer in force
    table = load_sss(old + sss_rows(effective_from=date(2025, 1, 1)))
    assert table.bracket(D(7500), ON).msc == D(7500)
    with pytest.raises(ValueError):
        table.bracket(D(7500), date(2024, 6, 1))  # in force there: ambiguous


@pytest.mark.parametrize("by,at", [
    ("  ", "2026-01-02"), ("HR", "  "), ("HR", "TODO"), ("HR", "no"), ("HR", 0),
    ("HR", "2999-01-01"),
])
def test_garbage_or_future_verification_is_unverified(by, at):
    rows = sss_rows(verified=True)
    rows[5]["verified_by"], rows[5]["verified_at"] = by, at
    assert load_sss(rows).verified is False
