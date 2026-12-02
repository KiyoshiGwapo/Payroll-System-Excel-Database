"""Withholding tax: the bracket formula only. All brackets come from the Tax_Table."""
from datetime import date
from decimal import Decimal

from payroll.domain.money import money
from payroll.domain.tables import TaxTable

_PERIOD_TYPES = ("MONTHLY", "SEMI_MONTHLY")


def withholding_tax(taxable_income: Decimal, period_type: str, table: TaxTable,
                    on: date) -> Decimal:
    """fixed_tax + (taxable - range_from) x percent_over, rounded to the cent.

    A negative taxable income yields 0.00. Raises ValueError (no amounts in the
    message) for a bad period_type or a non-finite / non-Decimal taxable_income.
    """
    if period_type not in _PERIOD_TYPES:
        raise ValueError("period_type must be MONTHLY or SEMI_MONTHLY")
    if not isinstance(taxable_income, Decimal) or not taxable_income.is_finite():
        raise ValueError("taxable_income must be a finite Decimal")
    if taxable_income < 0:
        return money(Decimal(0))
    b = table.bracket(taxable_income, period_type, on)
    return money(b.fixed_tax + (taxable_income - b.range_from) * b.percent_over)
