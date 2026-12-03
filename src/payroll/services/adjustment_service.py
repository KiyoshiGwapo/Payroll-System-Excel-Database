"""Adjustments to FINALIZED/ADJUSTED payroll.

Corrections never touch the original Payroll_Records money columns; they are appended
to Payroll_Adjustments. add_adjustment is ONE atomic save: adjustment row + audit row +
payroll status -> ADJUSTED, compare-and-set on the status that was read. Reports use
effective_value() (original + adjustments) so nothing is counted twice. Error text never
carries amounts or full IDs.

Known limitation (parked): single writer. Adjustment and audit ids are len+1 of the
sheet, and the compare-and-set only guards the payroll status, so two simultaneous
adjusters could collide on ids. Same root cause as the audit-id scheme in the workflow
service.
"""
from datetime import datetime
from decimal import Decimal, InvalidOperation

from payroll.domain.money import money
from payroll.repository.excel_repository import ExcelRepository
from payroll.services.payroll_service import _RESULT_COLUMNS, PayrollService, _num

# Net-pay impact multiplier per adjustable column (impact = multiplier * amount):
#   +1 earnings, net_pay (an adjustment to net pay IS its own impact)
#   -1 employee-side deductions and total_deductions
#    0 employer shares (sss_er, sss_ec, philhealth_er, pagibig_er): never enter net pay
ADJUSTABLE_FIELDS: dict[str, int] = {
    "basic_salary": 1, "ot_pay": 1, "nd_pay": 1, "holiday_pay": 1, "rest_day_pay": 1,
    "other_earnings": 1, "total_earnings": 1, "gross_salary": 1,
    "late_deduction": -1, "undertime_deduction": -1, "absence_deduction": -1,
    "sss_ee": -1, "philhealth_ee": -1, "pagibig_ee": -1, "withholding_tax": -1,
    "other_deductions": -1, "total_deductions": -1,
    "net_pay": 1,
    "sss_er": 0, "sss_ec": 0, "philhealth_er": 0, "pagibig_er": 0,
}

# Columns that are sums of other columns. Adjustments are per field and do NOT cascade:
# adjusting basic_salary does not change total_earnings, gross_salary or net_pay. Reports
# must use effective_value("net_pay") alone, OR the component rows alone; never sum
# net_pay_impact over all rows together with net_pay adjustments (double counting).
DERIVED_FIELDS = ("total_earnings", "gross_salary", "total_deductions", "net_pay")

MAX_ADJUSTMENT = Decimal("99999999.99")  # magnitude cap; sign/negative-result not checked


def _check_classification() -> None:
    # explicit raise (not assert) so it survives python -O
    if set(ADJUSTABLE_FIELDS) != set(_RESULT_COLUMNS):
        raise RuntimeError("ADJUSTABLE_FIELDS must classify exactly the payroll money columns.")


_check_classification()

_CENT = Decimal("0.01")


class NotAdjustable(Exception):
    """Only FINALIZED or ADJUSTED payroll can be adjusted."""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _required(value, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} is required.")
    return value.strip()


class AdjustmentService:
    def __init__(self, repo: ExcelRepository) -> None:
        self.repo = repo
        self._payroll = PayrollService(repo)

    @staticmethod
    def _check_field(field_name: str) -> None:
        if not isinstance(field_name, str) or field_name not in ADJUSTABLE_FIELDS:
            raise ValueError("Unknown or non-adjustable payroll field.")

    @staticmethod
    def _check_amount(amount) -> Decimal:
        if not isinstance(amount, Decimal) or not amount.is_finite():
            raise ValueError("Adjustment amount must be a finite Decimal.")
        if amount == 0:
            raise ValueError("Adjustment amount cannot be zero.")
        if abs(amount) > MAX_ADJUSTMENT:
            raise ValueError("Adjustment amount is outside the allowed range.")
        try:
            rounded = amount.quantize(_CENT)
        except InvalidOperation:
            raise ValueError("Adjustment amount is not a valid money amount.") from None
        if amount != rounded:
            raise ValueError("Adjustment amount must have at most 2 decimal places.")
        return rounded

    def list_adjustments(self, payroll_id: str) -> list[dict]:
        """Adjustments for one payroll, oldest first (the sheet is append-only)."""
        return [r for r in self.repo.read_all("Payroll_Adjustments")
                if r["payroll_id"] == payroll_id]

    def effective_value(self, payroll_id: str, field_name: str) -> Decimal:
        """Original stored value + sum of that field's adjustments (2dp)."""
        self._check_field(field_name)
        row = self._payroll._payroll_row(payroll_id)
        return self._effective(row, self.list_adjustments(payroll_id), field_name)

    @staticmethod
    def _effective(row: dict, adjustments: list[dict], field_name: str) -> Decimal:
        total = money(_num(row[field_name]))
        for a in adjustments:
            if a["field_name"] == field_name:
                total += _num(a["adjustment_amount"])
        return money(total)

    def add_adjustment(self, payroll_id: str, field_name: str, adjustment_amount: Decimal,
                       reason: str, description: str, user: str) -> str:
        self._check_field(field_name)
        amount = self._check_amount(adjustment_amount)
        reason = _required(reason, "A reason")
        description = _required(description, "A description")
        user = _required(user, "A user")
        row = self._payroll._payroll_row(payroll_id)
        status = str(row["status"] or "").strip().upper()
        if status not in ("FINALIZED", "ADJUSTED"):
            raise NotAdjustable(
                f"Payroll is {row['status']}; only FINALIZED or ADJUSTED payroll can be adjusted."
            )
        existing = self.list_adjustments(payroll_id)
        previous = self._effective(row, existing, field_name)
        impact = money(amount * ADJUSTABLE_FIELDS[field_name])
        now = _now()
        adj_id = f"ADJ-{1 + len(self.repo.read_all('Payroll_Adjustments')):06d}"
        audit = {
            "audit_id": f"AUD-{1 + len(self.repo.read_all('Audit_Logs')):06d}",
            "timestamp": now, "user_id": user, "action": "ADJUSTMENT",
            "entity": "PAYROLL", "entity_id": payroll_id,
            "employee_id": row["employee_id"], "previous_status": status,
            "new_status": "ADJUSTED",
            "details": f"adjustment_id={adj_id}; field={field_name}",
        }
        adjustment = {
            "adjustment_id": adj_id, "payroll_id": payroll_id,
            "employee_id": row["employee_id"], "period_id": row["period_id"],
            "field_name": field_name, "previous_value": previous,
            "adjustment_amount": amount, "new_value": money(previous + amount),
            "net_pay_impact": impact, "reason": reason, "description": description,
            "adjusted_by": user, "adjusted_at": now,
        }
        self.repo.update_and_append(
            "Payroll_Records", "payroll_id", payroll_id, {"status": "ADJUSTED"},
            {"Payroll_Adjustments": [adjustment], "Audit_Logs": [audit]},
            expected={"status": row["status"]},
        )
        return adj_id
