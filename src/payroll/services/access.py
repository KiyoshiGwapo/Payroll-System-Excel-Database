"""Role checks in the service layer (SECURITY.md section 2) and the user session.

Hiding a button is not security: every action the UI offers goes through
`SecuredServices`, which refuses the call when the user's role does not allow it.
"""
from decimal import Decimal
from pathlib import Path

from payroll.domain.models import Attendance
from payroll.domain.period_calc import Period
from payroll.repository.excel_repository import ExcelRepository
from payroll.services import import_service
from payroll.services.adjustment_service import AdjustmentService
from payroll.services.attendance_service import AttendanceService
from payroll.services.config_service import ConfigService
from payroll.services.payroll_service import PayrollService
from payroll.services.payslip_service import PayslipService
from payroll.services.report_service import ReportService
from payroll.services.workflow_service import WorkflowService

ROLES = ("HR_STAFF", "HR_APPROVER", "ADMIN")

_STAFF = frozenset({"view", "edit_draft", "enter_attendance", "review"})
PERMISSIONS: dict[str, frozenset[str]] = {
    "HR_STAFF": _STAFF,
    "HR_APPROVER": _STAFF | {"return_to_draft", "finalize", "adjust", "view_audit"},
    # ADMIN has full access (user decision 2026-12-03): everything HR_APPROVER can do, plus settings and users.
    "ADMIN": _STAFF | {"return_to_draft", "finalize", "adjust", "view_audit",
                       "manage_settings", "manage_users"},
}


class PermissionDenied(Exception):
    """The user's role does not allow this action."""


class LoginError(Exception):
    """Unknown or inactive user."""


def can(role: str, action: str) -> bool:
    return action in PERMISSIONS.get(role, frozenset())


def open_session(repo: ExcelRepository, username: str) -> "SecuredServices":
    """Look the user up in the Users sheet. Unknown or inactive users cannot sign in."""
    name = str(username or "").strip().casefold()
    for u in repo.read_all("Users"):
        if str(u["username"] or "").strip().casefold() == name and name:
            active = str(u["is_active"]).strip().lower() not in ("false", "no", "0", "off", "none")
            if not active:
                raise LoginError("This user is not active. Ask an administrator.")
            if u["role"] not in ROLES:
                raise LoginError("This user has no valid role. Ask an administrator.")
            return SecuredServices(repo, str(u["username"]), u["role"])
    raise LoginError("Unknown user. Ask an administrator to add you.")


class SecuredServices:
    """One signed-in user. The only door the UI uses to reach the services."""

    def __init__(self, repo: ExcelRepository, user: str, role: str) -> None:
        if role not in ROLES:
            raise ValueError(f"Unknown role: {role!r}")
        if not str(user or "").strip():
            raise ValueError("A user is required.")
        self.repo, self.user, self.role = repo, user, role

    def _need(self, action: str) -> None:
        if not can(self.role, action):
            raise PermissionDenied(f"Your role ({self.role}) is not allowed to do this.")

    def can(self, action: str) -> bool:
        return can(self.role, action)

    # ---- read ----------------------------------------------------------
    def employees(self) -> list[dict]:
        self._need("view")
        return self.repo.read_all("Employees")

    def payroll_records(self) -> list[dict]:
        self._need("view")
        return self.repo.read_all("Payroll_Records")

    def adjustments(self, payroll_id: str) -> list[dict]:
        self._need("view")
        return AdjustmentService(self.repo).list_adjustments(payroll_id)

    def effective_value(self, payroll_id: str, field_name: str) -> Decimal:
        self._need("view")
        return AdjustmentService(self.repo).effective_value(payroll_id, field_name)

    def attendance(self, employee_id: str, period_id: str) -> Attendance | None:
        self._need("view")
        return AttendanceService(self.repo).get(employee_id, period_id)

    def reports(self) -> ReportService:
        self._need("view")
        return ReportService(self.repo)

    def render_payslip(self, payroll_id: str, out_dir: Path) -> Path:
        self._need("view")
        return PayslipService(self.repo).render_payslip(payroll_id, out_dir)

    def audit_log(self) -> list[dict]:
        self._need("view_audit")
        return self.repo.read_all("Audit_Logs")

    # ---- attendance ----------------------------------------------------
    def save_attendance(self, employee_id: str, period: Period, att: Attendance) -> str:
        self._need("enter_attendance")
        return AttendanceService(self.repo).save_manual(employee_id, period, att, self.user)

    def import_preview(self, file: Path, max_rows: int = 20):
        self._need("enter_attendance")
        return import_service.preview(file, max_rows)

    def import_validate(self, file: Path, mapping: dict, period: Period):
        self._need("enter_attendance")
        return import_service.validate(file, mapping, period, self.repo)

    def import_confirm(self, report) -> str:
        self._need("enter_attendance")
        return import_service.confirm(report, self.user)

    # ---- payroll -------------------------------------------------------
    def create_payroll(self, employee_id: str, period: Period) -> str:
        self._need("edit_draft")
        return PayrollService(self.repo).create_draft(employee_id, period, self.user)

    def recalculate(self, payroll_id: str):
        self._need("edit_draft")
        return PayrollService(self.repo).recalculate(payroll_id, self.user)

    def set_other_items(self, payroll_id: str, earnings: Decimal, deductions: Decimal):
        self._need("edit_draft")
        return PayrollService(self.repo).set_other_items(payroll_id, earnings, deductions, self.user)

    def delete_draft(self, payroll_id: str) -> None:
        self._need("edit_draft")
        PayrollService(self.repo).delete_draft(payroll_id, self.user)

    def review(self, payroll_id: str) -> None:
        self._need("review")
        WorkflowService(self.repo).review(payroll_id, self.user)

    def return_to_draft(self, payroll_id: str, note: str = "") -> None:
        self._need("return_to_draft")
        WorkflowService(self.repo).return_to_draft(payroll_id, self.user, note)

    def finalize(self, payroll_id: str) -> None:
        self._need("finalize")
        WorkflowService(self.repo).finalize(payroll_id, self.user)

    def add_adjustment(self, payroll_id: str, field_name: str, amount: Decimal,
                       reason: str, description: str) -> str:
        self._need("adjust")
        return AdjustmentService(self.repo).add_adjustment(
            payroll_id, field_name, amount, reason, description, self.user)

    # ---- settings and users -------------------------------------------
    def config_rows(self, sheet: str) -> list[dict]:
        self._need("manage_settings")
        return ConfigService(self.repo).list_rows(sheet)

    def set_verified(self, sheet: str, index: int, verified: bool) -> None:
        self._need("manage_settings")
        ConfigService(self.repo).set_verified(sheet, index, verified, self.user)

    def add_user(self, username: str, full_name: str, role: str) -> str:
        self._need("manage_users")
        return ConfigService(self.repo).add_user(username, full_name, role, self.user)
