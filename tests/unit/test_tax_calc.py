"""Withholding tax: bracket formula only. Brackets come from the shared fixture rows
(BIR TRAIN reference values, UNVERIFIED). All amounts are fake."""
from datetime import date
from decimal import Decimal as D

import pytest
from support.statutory_rows import tax_rows

from payroll.domain.tables import load_tax
from payroll.domain.tax_calc import withholding_tax

ON = date(2025, 6, 15)
TABLE = load_tax(tax_rows())


@pytest.mark.parametrize("taxable, expected", [
    ("20000", "0.00"),          # bracket (0, 0, 0): 0 + 20000 x 0
    ("20833", "0.00"),          # bracket 20833 start: 0 + 0 x 0.15
    ("20834", "0.15"),          # 0 + 1 x 0.15
    ("25000", "625.05"),        # (25000-20833) x 0.15 = 4167 x 0.15 = 625.05
    ("33333", "2500.00"),       # bracket 33333 start: 2500 + 0
    ("50000", "5833.40"),       # 2500 + 16667 x 0.20 = 2500 + 3333.40
    ("66667", "10833.00"),      # bracket 66667 start: 10833 + 0
    ("100000", "19166.25"),     # 10833 + 33333 x 0.25 = 10833 + 8333.25
    ("166667", "40833.33"),     # bracket 166667 start
    ("300000", "80833.23"),     # 40833.33 + 133333 x 0.30 = 40833.33 + 39999.90
    ("666667", "200833.33"),    # bracket 666667 start
    ("800000", "247499.88"),    # 200833.33 + 133333 x 0.35 = 200833.33 + 46666.55
])
def test_monthly_brackets(taxable, expected):
    assert str(withholding_tax(D(taxable), "MONTHLY", TABLE, ON)) == expected


@pytest.mark.parametrize("taxable, expected", [
    ("10000", "0.00"),          # first bracket
    ("10417", "0.00"),          # exact bracket start: 0 + 0 x 0.15
    ("16666", "937.35"),        # (16666-10417) x 0.15 = 6249 x 0.15
    ("16667", "1250.00"),       # exact bracket start: 1250 + 0 x 0.20
    ("25000", "2916.60"),       # 1250 + 8333 x 0.20 = 1250 + 1666.60
    ("33333", "5416.67"),       # bracket start
    ("83333", "20416.67"),      # bracket start
    ("333333", "100416.67"),    # bracket start
    ("400000", "123750.12"),    # 100416.67 + 66667 x 0.35 = 100416.67 + 23333.45
])
def test_semi_monthly_brackets(taxable, expected):
    assert str(withholding_tax(D(taxable), "SEMI_MONTHLY", TABLE, ON)) == expected


def test_below_exemption_is_zero():
    assert str(withholding_tax(D("15000.00"), "MONTHLY", TABLE, ON)) == "0.00"


def test_semi_monthly_uses_semi_monthly_table():
    monthly = withholding_tax(D("25000"), "MONTHLY", TABLE, ON)
    semi = withholding_tax(D("25000"), "SEMI_MONTHLY", TABLE, ON)
    assert str(monthly) == "625.05"
    assert str(semi) == "2916.60"
    assert monthly != semi


def test_negative_taxable_is_zero():
    assert str(withholding_tax(D("-100.00"), "MONTHLY", TABLE, ON)) == "0.00"


def test_zero_taxable_is_zero():
    assert str(withholding_tax(D("0"), "SEMI_MONTHLY", TABLE, ON)) == "0.00"


def test_rounds_half_up_at_the_cent():
    # (20833.50 - 20833) x 0.15 = 0.075 -> 0.08
    assert str(withholding_tax(D("20833.50"), "MONTHLY", TABLE, ON)) == "0.08"


def test_rounds_half_up_not_half_even_on_exact_tie():
    # 2500 + (33333.025 - 33333) x 0.20 = 2500.005 exactly; half-up -> 2500.01
    # (half-even would give 2500.00, so this case discriminates the rounding mode)
    assert str(withholding_tax(D("33333.025"), "MONTHLY", TABLE, ON)) == "2500.01"


@pytest.mark.parametrize("period, taxable, expected", [
    ("MONTHLY", "20832.99", "0.00"),        # just below 20833 start
    ("MONTHLY", "20833.01", "0.00"),        # 0.01 x 0.15 = 0.0015 -> 0.00
    ("MONTHLY", "33332.99", "1875.00"),     # 12499.99 x 0.15 = 1874.9985 -> 1875.00
    ("MONTHLY", "33333.01", "2500.00"),     # 2500 + 0.01 x 0.20 = 2500.002
    ("SEMI_MONTHLY", "10416.99", "0.00"),   # just below 10417 start
    ("SEMI_MONTHLY", "16666.99", "937.50"), # 6249.99 x 0.15 = 937.4985 -> 937.50
    ("SEMI_MONTHLY", "16667.01", "1250.00"),  # 1250 + 0.01 x 0.20 = 1250.002
])
def test_one_cent_around_bracket_boundaries(period, taxable, expected):
    assert str(withholding_tax(D(taxable), period, TABLE, ON)) == expected


def test_result_is_quantized_to_two_places():
    assert str(withholding_tax(D("20833.504"), "MONTHLY", TABLE, ON)) == "0.08"  # 0.0756 -> 0.08
    assert str(withholding_tax(D("33333"), "MONTHLY", TABLE, ON)) == "2500.00"


@pytest.mark.parametrize("bad", ["WEEKLY", "monthly", "", None])
def test_invalid_period_type_raises(bad):
    with pytest.raises(ValueError, match="period_type"):
        withholding_tax(D("25000"), bad, TABLE, ON)


@pytest.mark.parametrize("bad", [25000, 25000.0, "25000", None, D("NaN"), D("Infinity")])
def test_non_decimal_or_non_finite_raises(bad):
    with pytest.raises(ValueError, match="taxable_income") as exc:
        withholding_tax(bad, "MONTHLY", TABLE, ON)
    assert "25000" not in str(exc.value)


def test_effective_date_picks_the_group_in_force():
    old = {"effective_from": date(2025, 1, 1), "effective_to": date(2025, 12, 31),
           "period_type": "MONTHLY", "range_from": D(0), "range_to": None,
           "fixed_tax": D(0), "percent_over": D("0.10"),
           "verified_by": None, "verified_at": None}
    new = {**old, "effective_from": date(2026, 1, 1), "effective_to": None,
           "percent_over": D("0.20")}
    table = load_tax([old, new])
    assert str(withholding_tax(D("1000"), "MONTHLY", table, date(2025, 12, 31))) == "100.00"
    assert str(withholding_tax(D("1000"), "MONTHLY", table, date(2026, 1, 1))) == "200.00"
