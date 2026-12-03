from decimal import Decimal

import pytest

from payroll.domain.statutory_calc import allocate

D = Decimal
Z = D("0.00")


def test_split_even_sums_to_monthly():
    a = allocate(D("1000.00"), "SPLIT_EVEN", 1, Z)
    b = allocate(D("1000.00"), "SPLIT_EVEN", 2, a)
    assert str(a) == "500.00" and str(b) == "500.00"
    assert a + b == D("1000.00")


def test_odd_centavo_goes_to_cutoff2():
    # 1250.25 / 2 = 625.125 -> cutoff 1 rounds DOWN to 625.12, cutoff 2 gets 625.13
    a = allocate(D("1250.25"), "SPLIT_EVEN", 1, Z)
    b = allocate(D("1250.25"), "SPLIT_EVEN", 2, a)
    assert str(a) == "625.12"
    assert str(b) == "625.13"
    assert a + b == D("1250.25")
    # 0.01: cutoff 1 gets nothing, cutoff 2 gets the centavo
    assert str(allocate(D("0.01"), "SPLIT_EVEN", 1, Z)) == "0.00"
    assert str(allocate(D("0.01"), "SPLIT_EVEN", 2, Z)) == "0.01"


def test_first_cutoff_rule():
    assert str(allocate(D("900.50"), "FIRST_CUTOFF", 1, Z)) == "900.50"
    assert str(allocate(D("900.50"), "FIRST_CUTOFF", 2, Z)) == "0.00"


def test_second_cutoff_rule():
    assert str(allocate(D("900.50"), "SECOND_CUTOFF", 1, Z)) == "0.00"
    assert str(allocate(D("900.50"), "SECOND_CUTOFF", 2, Z)) == "900.50"


def test_recalculating_cutoff1_does_not_double_deduct():
    due = D("1250.25")
    first = allocate(due, "SPLIT_EVEN", 1, Z)
    assert str(first) == "625.12"
    # cutoff 1 recalculated after the whole month is already deducted elsewhere
    assert str(allocate(due, "SPLIT_EVEN", 1, due)) == "0.00"
    # cutoff 2 with cutoff 1 already deducted gets exactly the remainder
    second = allocate(due, "SPLIT_EVEN", 2, first)
    assert str(second) == "625.13"
    assert first + second == due
    # partial prior deduction caps cutoff 1
    assert str(allocate(due, "SPLIT_EVEN", 1, D("1000.00"))) == "250.25"
    assert str(allocate(due, "SPLIT_EVEN", 1, D("2000.00"))) == "0.00"


@pytest.mark.parametrize("cents", range(0, 40))
def test_two_dp_inputs_always_sum_to_monthly(cents):
    due = D("1000.00") + D(cents) / 100
    a = allocate(due, "SPLIT_EVEN", 1, Z)
    b = allocate(due, "SPLIT_EVEN", 2, a)
    assert a + b == due


def test_monthly_schedule_deducts_full():
    assert str(allocate(D("1250.25"), "SPLIT_EVEN", None, Z)) == "1250.25"
    assert str(allocate(D("1250.25"), "FIRST_CUTOFF", None, D("250.25"))) == "1000.00"
    assert str(allocate(D("1250.25"), "SECOND_CUTOFF", None, D("5000"))) == "0.00"


def test_result_rounded_to_two_places():
    assert str(allocate(D("100"), "FIRST_CUTOFF", 1, Z)) == "100.00"
    assert str(allocate(D("100.50"), "FIRST_CUTOFF", None, Z)) == "100.50"


@pytest.mark.parametrize("due,done", [(D("100.005"), Z), (D("100.00"), D("0.005"))])
def test_more_than_two_decimal_places_rejected(due, done):
    with pytest.raises(ValueError) as e:
        allocate(due, "SPLIT_EVEN", 1, done)
    assert "005" not in str(e.value)


@pytest.mark.parametrize("rule", ["", "split_even", "BOTH", None])
def test_unknown_rule_rejected(rule):
    with pytest.raises(ValueError) as e:
        allocate(D("1234.56"), rule, 1, Z)
    assert "1234" not in str(e.value)


@pytest.mark.parametrize("cutoff", [0, 3, -1, True, "1", 1.0])
def test_invalid_cutoff_rejected(cutoff):
    with pytest.raises(ValueError) as e:
        allocate(D("1234.56"), "SPLIT_EVEN", cutoff, Z)
    assert "1234" not in str(e.value)


@pytest.mark.parametrize("due,done", [
    (1250.25, Decimal("0")), (Decimal("1250.25"), 0.0), (Decimal("1250.25"), 0),
    ("1250.25", Decimal("0")), (Decimal("NaN"), Decimal("0")),
    (Decimal("Infinity"), Decimal("0")), (Decimal("-1250.25"), Decimal("0")),
    (Decimal("1250.25"), Decimal("-1.00")),
])
def test_bad_amounts_rejected_without_leaking(due, done):
    with pytest.raises(ValueError) as e:
        allocate(due, "SPLIT_EVEN", 1, done)
    assert "1250" not in str(e.value)
