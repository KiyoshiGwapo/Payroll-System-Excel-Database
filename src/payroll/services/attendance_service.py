"""Manual attendance entry. Never calculates or finalizes payroll."""
import re
from datetime import datetime
from decimal import Decimal

from payroll.domain.models import Attendance
from payroll.domain.period_calc import Period
from payroll.repository.excel_repository import ExcelRepository

ATTENDANCE_FIELDS = (
    "regular_days", "paid_leave_days", "unpaid_leave_days", "absences",
    "ot_hours", "nd_hours", "holiday_hours", "special_holiday_hours",
    "rest_day_hours", "late_minutes", "undertime_minutes",
)
_DAY_FIELDS = ("regular_days", "paid_leave_days", "unpaid_leave_days", "absences")
LOCKED_STATUSES = frozenset({"FINALIZED", "ADJUSTED"})


class PeriodLocked(Exception):
    """Raised when payroll for the employee and period is finalized or adjusted."""


def _num(value) -> Decimal:
    return Decimal(str(value)) if value not in (None, "") else Decimal(0)


def next_attendance_id(repo: ExcelRepository) -> str:
    """Next ATT-000001 style id: highest numeric suffix in use plus one."""
    top = 0
    for row in repo.read_all("Attendance_Records"):
        m = re.fullmatch(r"ATT-([0-9]+)", str(row["attendance_id"] or "").strip())
        if m:
            top = max(top, int(m.group(1)))
    return f"ATT-{top + 1:06d}"


class AttendanceService:
    def __init__(self, repo: ExcelRepository) -> None:
        self.repo = repo

    def _find(self, employee_id: str, period_id: str) -> dict | None:
        for row in self.repo.read_all("Attendance_Records"):
            if row["employee_id"] == employee_id and row["period_id"] == period_id:
                return row
        return None

    def _is_locked(self, employee_id: str, period_id: str) -> bool:
        return any(
            r["employee_id"] == employee_id
            and r["period_id"] == period_id
            and str(r["status"] or "").strip().upper() in LOCKED_STATUSES
            for r in self.repo.read_all("Payroll_Records")
        )

    def save_manual(self, employee_id: str, period: Period, att: Attendance, user: str) -> str:
        length = (period.end - period.start).days + 1
        if sum((getattr(att, f) for f in _DAY_FIELDS), Decimal(0)) > length:
            raise ValueError(
                f"Attendance days exceed the {length} days in period {period.period_id}."
            )
        if self._is_locked(employee_id, period.period_id):
            raise PeriodLocked(
                "Payroll for this employee and period is already finalized or adjusted; "
                "use Payroll_Adjustments."
            )
        now = datetime.now().isoformat(timespec="seconds")
        values = {f: str(getattr(att, f)) for f in ATTENDANCE_FIELDS}
        existing = self._find(employee_id, period.period_id)
        if existing:
            self.repo.update(
                "Attendance_Records", "attendance_id", existing["attendance_id"],
                {**values, "status": "REVIEWED", "updated_by": user, "updated_at": now},
            )
            return existing["attendance_id"]
        aid = next_attendance_id(self.repo)
        self.repo.append(
            "Attendance_Records",
            {
                "attendance_id": aid, "employee_id": employee_id,
                "period_id": period.period_id, "source": "MANUAL",
                **values, "status": "REVIEWED",
                "created_by": user, "created_at": now,
                "updated_by": user, "updated_at": now,
            },
        )
        return aid

    def get(self, employee_id: str, period_id: str) -> Attendance | None:
        row = self._find(employee_id, period_id)
        if row is None:
            return None
        return Attendance(**{f: _num(row[f]) for f in ATTENDANCE_FIELDS})
