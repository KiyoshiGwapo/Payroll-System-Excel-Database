"""Payroll workflow: DRAFT -> REVIEWED -> FINALIZED, with an audit row per transition.

Every transition is ONE atomic save (row update + Audit_Logs append). Finalizing
locks the money; later changes go through Payroll_Adjustments. Error text never
carries salary amounts or government IDs.
"""
from datetime import date, datetime

from payroll.domain.models import _date
from payroll.domain.money import money
from payroll.domain.period_calc import Period
from payroll.domain.tables import row_is_verified
from payroll.domain.status import Status, check_transition
from payroll.repository.excel_repository import ExcelRepository
from payroll.services.payroll_service import (
    _RESULT_COLUMNS, PayrollService, _num, period_from_id,
)

SOD_SETTING = "segregation_of_duties"
_TRUE = {"true", "yes", "1", "on"}
_FALSE = {"false", "no", "0", "off"}
_STATUTORY_SHEETS = ("SSS_Table", "PhilHealth_Table", "PagIBIG_Table", "Tax_Table")


class RequiredConfigUnverified(Exception):
    """A statutory table or the employee's salary rule is not verified."""


class StalePayroll(Exception):
    """Stored payroll amounts no longer match a fresh calculation."""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class WorkflowService:
    def __init__(self, repo: ExcelRepository) -> None:
        self.repo = repo
        self._payroll = PayrollService(repo)

    # ---- helpers -------------------------------------------------------
    def _status(self, row: dict) -> Status:
        try:
            return Status(str(row["status"] or "").strip().upper())
        except ValueError:
            raise ValueError("Payroll has an unrecognized status.") from None

    @staticmethod
    def _check_user(user: str) -> None:
        if not isinstance(user, str) or not user.strip():
            raise ValueError("A user is required.")

    def _sod_on(self) -> bool:
        """Default ON (decision D6) when the setting is missing, blank or unrecognized;
        only an explicit false/no/0/off turns it off."""
        for r in self.repo.read_all("Settings"):
            if r["key"] == SOD_SETTING:
                return str(r["value"] or "").strip().lower() not in _FALSE
        return True

    def _audit(self, row: dict, user: str, old: Status, new: Status, details: str) -> dict:
        n = 1 + len(self.repo.read_all("Audit_Logs"))
        return {
            "audit_id": f"AUD-{n:06d}", "timestamp": _now(), "user_id": user,
            "action": "STATUS_CHANGE", "entity": "PAYROLL", "entity_id": row["payroll_id"],
            "employee_id": row["employee_id"], "previous_status": old.value,
            "new_status": new.value, "details": details,
        }

    def _transition(self, row: dict, old: Status, new: Status, user: str,
                    changes: dict, details: str, stamp: str) -> None:
        # compare-and-set on the status this transition was validated against
        audit = self._audit(row, user, old, new, details)
        audit["timestamp"] = stamp
        self.repo.update_and_append(
            "Payroll_Records", "payroll_id", row["payroll_id"],
            {"status": new.value, **changes}, {"Audit_Logs": [audit]},
            expected={"status": old.value},
        )

    def _check_fresh(self, row: dict) -> None:
        fresh = self._payroll.recompute(row["payroll_id"])
        stale = [c for c in _RESULT_COLUMNS
                 if money(_num(row[c])) != money(getattr(fresh, c))]
        if stale:
            raise StalePayroll(
                "Stored payroll no longer matches the current attendance, rules or tables "
                f"(differs in: {', '.join(stale)}). Recalculate it first."
            )

    def _in_force_rows(self, sheet: str, on: date, period_type: str | None = None
                       ) -> list[dict]:
        rows = []
        for r in self.repo.read_all(sheet):
            if period_type is not None and                     str(r.get("period_type") or "").strip().upper() != period_type:
                continue
            start = _date(r.get("effective_from"), "effective_from", sheet)
            end = _date(r.get("effective_to"), "effective_to", sheet)
            if start is not None and start <= on and (end is None or on <= end):
                rows.append((start, r))
        if not rows:
            return []
        latest = max(s for s, _ in rows)
        return [r for s, r in rows if s == latest]

    def _check_verified(self, row: dict) -> None:
        period: Period = period_from_id(row["period_id"])
        for sheet in _STATUTORY_SHEETS:
            ptype = period.schedule.strip().upper() if sheet == "Tax_Table" else None
            rows = self._in_force_rows(sheet, period.end, ptype)
            if not rows or not all(row_is_verified(r) for r in rows):
                raise RequiredConfigUnverified(
                    f"{sheet} is not verified for this period; HR must verify it "
                    "before payroll can be finalized."
                )
        emp = next((e for e in self.repo.read_all("Employees")
                    if e["employee_id"] == row["employee_id"]), None)
        if emp is None:
            raise KeyError("Employee not found for this payroll.")
        rule_id = emp["salary_rule_id"]
        rule = next((r for r in self.repo.read_all("Salary_Rules")
                     if r["rule_id"] == rule_id), None)
        if rule is None or not row_is_verified(rule):
            raise RequiredConfigUnverified(
                f"Salary rule {rule_id} is not verified; HR must verify it "
                "before payroll can be finalized."
            )

    # ---- public API ----------------------------------------------------
    def review(self, payroll_id: str, user: str) -> None:
        self._check_user(user)
        row = self._payroll._payroll_row(payroll_id)
        old = self._status(row)
        check_transition(old, Status.REVIEWED)
        self._check_fresh(row)
        now = _now()
        self._transition(row, old, Status.REVIEWED, user,
                         {"reviewed_by": user, "reviewed_at": now}, "review", now)

    def return_to_draft(self, payroll_id: str, user: str, note: str = "") -> None:
        self._check_user(user)
        row = self._payroll._payroll_row(payroll_id)
        old = self._status(row)
        check_transition(old, Status.DRAFT)
        now = _now()
        self._transition(row, old, Status.DRAFT, user,
                         {"reviewed_by": None, "reviewed_at": None},
                         f"return_to_draft; note={note}" if note else "return_to_draft", now)

    def finalize(self, payroll_id: str, user: str) -> None:
        self._check_user(user)
        row = self._payroll._payroll_row(payroll_id)
        old = self._status(row)
        check_transition(old, Status.FINALIZED)
        preparer = str(row["created_by"] or "").strip().casefold()
        if self._sod_on() and (not preparer or preparer == user.strip().casefold()):
            raise PermissionError(
                "Segregation of duties: the user who prepared this payroll cannot finalize it."
            )
        self._check_verified(row)
        self._check_fresh(row)
        self.repo.backup()  # failure aborts here, before anything is written
        now = _now()
        self._transition(row, old, Status.FINALIZED, user,
                         {"finalized_by": user, "finalized_at": now}, "finalize", now)
