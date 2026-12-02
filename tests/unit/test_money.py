from decimal import Decimal

import pytest

from payroll.domain.money import D, money


def test_money_rounds_half_up():
    assert money(D("2.675")) == Decimal("2.68")


def test_money_has_two_decimal_places():
    assert str(money(D("5"))) == "5.00"


def test_D_accepts_str_and_int():
    assert D("1.10") == Decimal("1.10")
    assert D(3) == Decimal("3")


def test_D_rejects_float():
    with pytest.raises(TypeError):
        D(1.1)
