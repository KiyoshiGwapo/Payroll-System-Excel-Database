"""Monthly SSS, PhilHealth and Pag-IBIG contributions.

Every rate, bracket and cap comes from the table objects; nothing is hard-coded.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from payroll.domain.models import Employee, SalaryRule
from payroll.domain.money import money
from payroll.domain.tables import PagibigTable, PhilHealthTable, SssTable, Tables

_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Contribution:
    ee: Decimal
    er: Decimal
    ec: Decimal


def _check_base(base: Decimal, name: str) -> None:
    if not isinstance(base, Decimal) or not base.is_finite():
        raise ValueError(f"{name}: base must be a finite Decimal")
    if base < 0:
        raise ValueError(f"{name}: base must not be negative")


def contribution_base(emp: Employee, rule: SalaryRule) -> Decimal:
    """Monthly base for contributions (unrounded): monthly salary, or daily rate x
    the rule's configured working days per month."""
    if emp.salary_type == "MONTHLY":
        return emp.monthly_salary
    return emp.daily_rate * rule.working_days_per_month


def sss_monthly(base: Decimal, table: SssTable, on: date) -> Contribution:
    b = table.bracket(base, on)
    return Contribution(money(b.ee_share), money(b.er_share), money(b.ec))


def philhealth_monthly(base: Decimal, table: PhilHealthTable, on: date) -> Contribution:
    _check_base(base, "PhilHealth_Table")
    rate, ee_split, floor, ceiling = table.params(on)
    premium = money(min(max(base, floor), ceiling) * rate)
    ee = money(premium * ee_split)
    return Contribution(ee, premium - ee, _ZERO)


def pagibig_monthly(base: Decimal, table: PagibigTable, on: date,
                    custom_ee: Decimal | None) -> Contribution:
    _check_base(base, "PagIBIG_Table")
    ee_rate, er_rate, cap = table.params(on)
    capped = min(base, cap)
    ee = money(capped * ee_rate)
    er = money(capped * er_rate)
    if custom_ee is not None and custom_ee > ee:
        ee = money(custom_ee)
    return Contribution(ee, er, _ZERO)


def statutory_for_employee(emp: Employee, base: Decimal, tables: Tables,
                           on: date) -> dict[str, Contribution]:
    """Monthly SSS, PhilHealth and Pag-IBIG for one employee. A disabled flag gives
    zero for that key, employer share included. Withholding tax is handled elsewhere."""
    zero = Contribution(_ZERO, _ZERO, _ZERO)
    return {
        "sss": sss_monthly(base, tables.sss, on) if emp.sss_enabled else zero,
        "philhealth": (philhealth_monthly(base, tables.philhealth, on)
                       if emp.philhealth_enabled else zero),
        "pagibig": (pagibig_monthly(base, tables.pagibig, on, emp.pagibig_custom_ee)
                    if emp.pagibig_enabled else zero),
    }
