"""Decimal helpers. Money is never a float."""
from decimal import ROUND_HALF_UP, Decimal

_CENT = Decimal("0.01")


def D(value) -> Decimal:
    """Build a Decimal from str, int or Decimal. Floats are rejected."""
    if isinstance(value, float):
        raise TypeError("floats are not allowed for money; pass a str or Decimal")
    return Decimal(value)


def money(value: Decimal) -> Decimal:
    """Round to 2 decimal places, ROUND_HALF_UP."""
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)
