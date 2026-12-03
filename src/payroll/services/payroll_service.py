"""Payroll creation and calculation (DRAFT only). Never finalizes payroll.

Statutory contributions are split across cutoffs by the Settings key
statutory_allocation_rule (default SPLIT_EVEN); the salary rule's HALF/DAYS_BASED
setting governs basic pay only.

Rates, rules and employee data come from the workbook; amounts are computed by
payroll.domain.payroll_calc.compute_payroll. Error text never carries amounts.
"""
import re
from datetime import datetime
from decimal import Decimal

from payroll.domain.models import Attendance, PayrollResult, employee_from_row, salary_rule_from_row
from payroll.domain.money import money
from payroll.domain.payroll_calc import STATUTORY_FIELDS, compute_payroll
from payroll.domain.period_calc import Period, monthly_period, semi_monthly_periods
from payroll.domain.tables import Tables, load_pagibig, load_philhealth, load_sss, load_tax
from payroll.repository.excel_repository import ExcelRepository, ImmutableRecord
from payroll.services.attendance_service import AttendanceService

CALC_VERSION = "1"
ALLOCATION_RULES = ("SPLIT_EVEN", "FIRST_CUTOFF", "SECOND_CUTOFF")
ALLOCATION_SETTING = "statutory_allocation_rule"
_RESULT_COLUMNS = (
    "basic_salary", "ot_pay", "nd_pay", "holiday_pay", "rest_day_pay", "other_earnings",
    "total_earnings", "gross_salary", "late_deduction", "undertime_deduction",
    "absence_deduction", "sss_ee", "philhealth_ee", "pagibig_ee", "withholding_tax",
    "other_deductions", "total_deductions", "net_pay", "sss_er", "sss_ec",
    "philhealth_er", "pagibig_er",
)


class DuplicatePayroll(Exception):
    """A payroll row already exists for this employee and period."""


class MissingAttendance(Exception):
    """No attendance record exists for this employee and period."""


class NotDraft(ImmutableRecord):
    """Payroll is no longer DRAFT, so it cannot be recalculated or edited."""


def _num(value) -> Decimal:
    return Decimal(str(value)) if value not in (None, "") else Decimal("0.00")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def period_from_id(period_id: str) -> Period:
    """Rebuild a Period from ids like 2026-12-A / 2026-12-B / 2026-12-M."""
    m = re.fullmatch(r"([0-9]{4})-([0-9]{2})-([ABM])", str(period_id))
    if not m:
        raise ValueError("Unrecognized period id.")
    year, month, kind = int(m[1]), int(m[2]), m[3]
    if kind == "M":
        return monthly_period(year, month)
    first, second = semi_monthly_periods(year, month)
    return first if kind == "A" else second


class PayrollService:
    def __init__(self, repo: ExcelRepository) -> None:
        self.repo = repo

    # ---- loading -------------------------------------------------------
    def _tables(self) -> Tables:
        r = self.repo.read_all
        return Tables(load_sss(r("SSS_Table")), load_philhealth(r("PhilHealth_Table")),
                      load_pagibig(r("PagIBIG_Table")), load_tax(r("Tax_Table")))

    def _allocation_rule(self) -> str:
        for row in self.repo.read_all("Settings"):
            if row["key"] == ALLOCATION_SETTING:
                value = str(row["value"] or "").strip().upper()
                if value == "":
                    return "SPLIT_EVEN"
                if value not in ALLOCATION_RULES:
                    raise ValueError(
                        f"Setting {ALLOCATION_SETTING} must be one of {ALLOCATION_RULES}."
                    )
                return value
        return "SPLIT_EVEN"

    def _employee(self, employee_id: str):
        for row in self.repo.read_all("Employees"):
            if row["employee_id"] == employee_id:
                return employee_from_row(row)
        raise KeyError("Employee not found.")

    def _rule(self, rule_id: str):
        for row in self.repo.read_all("Salary_Rules"):
            if row["rule_id"] == rule_id:
                return salary_rule_from_row(row)
        raise KeyError("Salary rule not found.")

    def _payroll_row(self, payroll_id: str) -> dict:
        for row in self.repo.read_all("Payroll_Records"):
            if row["payroll_id"] == payroll_id:
                return row
        raise KeyError("Payroll record not found.")

    @staticmethod
    def _require_draft(row: dict) -> None:
        if str(row["status"] or "").strip().upper() != "DRAFT":
            raise NotDraft(
                f"Payroll is {row['status']}; only DRAFT payroll can be recalculated, edited or deleted."
            )

    def _already_deducted(self, employee_id: str, period_id: str,
                          exclude_payroll_id: str | None) -> dict[str, Decimal]:
        """Statutory amounts the employee's OTHER payroll rows took in the same
        calendar month. Rows of any status count (a DRAFT or REVIEWED row is already
        committed to a cutoff); the row being calculated is excluded. Only DRAFT
        rows can be deleted (delete_draft), so a deleted row simply disappears; an abandoned
        REVIEWED row still counts until returned to draft and deleted."""
        month = period_id[:7]
        total = {k: Decimal("0.00") for k in STATUTORY_FIELDS}
        for row in self.repo.read_all("Payroll_Records"):
            if (row["employee_id"] == employee_id
                    and str(row["period_id"] or "")[:7] == month
                    and row["payroll_id"] != exclude_payroll_id):
                for k in STATUTORY_FIELDS:
                    total[k] += _num(row[k])
        return total

    def _compute(self, employee_id: str, period: Period, other_earnings: Decimal,
                 other_deductions: Decimal, exclude_payroll_id: str | None):
        emp = self._employee(employee_id)
        if emp.schedule != period.schedule:
            raise ValueError("Employee pay schedule does not match the payroll period.")
        rule = self._rule(emp.salary_rule_id)
        att = AttendanceService(self.repo).get(employee_id, period.period_id)
        if att is None:
            raise MissingAttendance(
                "No attendance record for this employee and period; enter or import it first."
            )
        result = compute_payroll(
            emp, rule, period, att, other_earnings, other_deductions, self._tables(),
            self._already_deducted(employee_id, period.period_id, exclude_payroll_id),
            allocation_rule=self._allocation_rule(),
        )
        return emp, result

    @staticmethod
    def _values(result: PayrollResult) -> dict:
        return {c: getattr(result, c) for c in _RESULT_COLUMNS}

    # ---- public API ----------------------------------------------------
    def recompute(self, payroll_id: str) -> PayrollResult:
        """Fresh result for an existing row from current attendance, rule, tables and the
        row's stored other_earnings/other_deductions. Read-only; excludes the row itself
        from already_deducted. Works for any status (used by the workflow stale check)."""
        row = self._payroll_row(payroll_id)
        _, result = self._compute(row["employee_id"], period_from_id(row["period_id"]),
                                  money(_num(row["other_earnings"])),
                                  money(_num(row["other_deductions"])), payroll_id)
        return result

    def create_draft(self, employee_id: str, period: Period, user: str) -> str:
        existing = self.repo.read_all("Payroll_Records")
        if any(r["employee_id"] == employee_id and r["period_id"] == period.period_id
               for r in existing):
            raise DuplicatePayroll("Payroll already exists for this employee and period.")
        emp, result = self._compute(employee_id, period, Decimal(0), Decimal(0), None)
        att_row = next(r for r in self.repo.read_all("Attendance_Records")
                       if r["employee_id"] == employee_id and r["period_id"] == period.period_id)
        # ids are never reused: take the max suffix over live rows AND deleted drafts
        prefix = f"PAY-{period.period_id}-"
        used = [str(r["payroll_id"] or "") for r in existing]
        used += [str(a["entity_id"] or "") for a in self.repo.read_all("Audit_Logs")
                 if a["action"] == "DELETE_DRAFT"]
        top = 0
        for u in used:
            m = re.fullmatch(re.escape(prefix) + r"([0-9]+)", u)
            if m:
                top = max(top, int(m[1]))
        payroll_id = f"{prefix}{top + 1:04d}"
        now = _now()
        audit_no = 1 + len(self.repo.read_all("Audit_Logs"))
        self.repo.append_multi({
            "Payroll_Records": [{
                "payroll_id": payroll_id, "employee_id": employee_id,
                "period_id": period.period_id, "schedule": period.schedule,
                "salary_type": emp.salary_type, "status": "DRAFT",
                "attendance_id": att_row["attendance_id"], **self._values(result),
                "created_by": user, "created_at": now, "calc_version": CALC_VERSION,
            }],
            "Audit_Logs": [{
                "audit_id": f"AUD-{audit_no:06d}", "timestamp": now, "user_id": user,
                "action": "STATUS_CHANGE", "entity": "PAYROLL", "entity_id": payroll_id,
                "employee_id": employee_id, "previous_status": None, "new_status": "DRAFT",
                "details": "create_draft; warnings=" + (",".join(result.warnings) or "none"),
            }],
        })
        return payroll_id

    def _audit_edit_row(self, row: dict, user: str, details: str) -> dict:
        n = 1 + len(self.repo.read_all("Audit_Logs"))
        return {
            "audit_id": f"AUD-{n:06d}", "timestamp": _now(), "user_id": user,
            "action": "EDIT", "entity": "PAYROLL", "entity_id": row["payroll_id"],
            "employee_id": row["employee_id"], "previous_status": "DRAFT",
            "new_status": "DRAFT", "details": details,
        }

    def _recalc_row(self, row: dict, other_earnings: Decimal, other_deductions: Decimal,
                    user: str, what: str) -> PayrollResult:
        period = period_from_id(row["period_id"])
        _, result = self._compute(row["employee_id"], period, other_earnings,
                                  other_deductions, row["payroll_id"])
        details = f"{what}; warnings=" + (",".join(result.warnings) or "none")
        self.repo.update_and_append(
            "Payroll_Records", "payroll_id", row["payroll_id"],
            {**self._values(result), "calc_version": CALC_VERSION},
            {"Audit_Logs": [self._audit_edit_row(row, user, details)]},
        )
        return result

    def delete_draft(self, payroll_id: str, user: str) -> None:
        """Physically remove a DRAFT row (it was never finalized) with an audit row, in
        ONE atomic save. REVIEWED, FINALIZED and ADJUSTED rows raise ImmutableRecord."""
        if not isinstance(user, str) or not user.strip():
            raise ValueError("A user is required.")
        row = self._payroll_row(payroll_id)
        self._require_draft(row)
        n = 1 + len(self.repo.read_all("Audit_Logs"))
        audit = {
            "audit_id": f"AUD-{n:06d}", "timestamp": _now(), "user_id": user,
            "action": "DELETE_DRAFT", "entity": "PAYROLL", "entity_id": payroll_id,
            "employee_id": row["employee_id"], "previous_status": "DRAFT",
            "new_status": "DELETED", "details": "delete_draft",
        }
        self.repo.delete_row_and_append(
            "Payroll_Records", "payroll_id", payroll_id, {"Audit_Logs": [audit]},
            expected={"status": "DRAFT"},
        )

    def recalculate(self, payroll_id: str, user: str) -> PayrollResult:
        """Recalculate one DRAFT row. Statutory amounts depend on the month's other rows,
        so after a change that affects the monthly due, recalculate every DRAFT cutoff
        of that month."""
        row = self._payroll_row(payroll_id)
        self._require_draft(row)
        return self._recalc_row(row, _num(row["other_earnings"]),
                                _num(row["other_deductions"]), user, "recalculate")

    def set_other_items(self, payroll_id: str, other_earnings: Decimal,
                        other_deductions: Decimal, user: str) -> PayrollResult:
        row = self._payroll_row(payroll_id)
        self._require_draft(row)
        for name, v in (("other_earnings", other_earnings),
                        ("other_deductions", other_deductions)):
            if not isinstance(v, Decimal) or not v.is_finite() or v < 0:
                raise ValueError(f"{name} must be a finite, non-negative Decimal.")
        return self._recalc_row(row, money(other_earnings), money(other_deductions), user,
                                "set_other_items: other_earnings, other_deductions")
