"""Settings, statutory tables and users: the "verified" flag and user management.

Every change writes an Audit_Logs row (action CONFIG_CHANGE). Audit text never carries
salary amounts or government IDs.
"""
from datetime import date, datetime

from payroll.repository.excel_repository import ExcelRepository

CONFIG_SHEETS = ("Settings", "Salary_Rules", "SSS_Table", "PhilHealth_Table",
                 "PagIBIG_Table", "Tax_Table")
ROLES = ("HR_STAFF", "HR_APPROVER", "ADMIN")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class ConfigService:
    def __init__(self, repo: ExcelRepository) -> None:
        self.repo = repo

    def _audit(self, user: str, entity_id: str, details: str) -> dict:
        n = 1 + len(self.repo.read_all("Audit_Logs"))
        return {
            "audit_id": f"AUD-{n:06d}", "timestamp": _now(), "user_id": user,
            "action": "CONFIG_CHANGE", "entity": "SETTINGS", "entity_id": entity_id,
            "details": details,
        }

    def list_rows(self, sheet: str) -> list[dict]:
        """Rows of a config sheet, each with its position under the key "_index"."""
        if sheet not in CONFIG_SHEETS:
            raise ValueError(f"{sheet!r} is not a configuration sheet.")
        return [{"_index": i, **r} for i, r in enumerate(self.repo.read_all(sheet))]

    def set_verified(self, sheet: str, index: int, verified: bool, user: str) -> None:
        if sheet not in CONFIG_SHEETS:
            raise ValueError(f"{sheet!r} is not a configuration sheet.")
        if not str(user or "").strip():
            raise ValueError("A user is required.")
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            raise ValueError("Row position must be a non-negative whole number.")
        if "verified_by" not in self.repo._check_sheet(sheet):
            raise ValueError(f"{sheet} has no verified flag.")
        if index >= len(self.repo.read_all(sheet)):
            raise KeyError(f"No row {index} in {sheet}.")
        changes = ({"verified_by": user, "verified_at": date.today()} if verified
                   else {"verified_by": None, "verified_at": None})
        self.repo.update_row_at(
            sheet, index, changes,
            {"Audit_Logs": [self._audit(
                user, f"{sheet}[{index}]", "verified" if verified else "verification removed")]})

    def add_user(self, username: str, full_name: str, role: str, actor: str) -> str:
        username = str(username or "").strip()
        if not username:
            raise ValueError("A username is required.")
        if role not in ROLES:
            raise ValueError(f"Role must be one of {', '.join(ROLES)}.")
        users = self.repo.read_all("Users")
        if any(str(u["username"] or "").strip().casefold() == username.casefold()
               for u in users):
            raise ValueError("That username already exists.")
        top = 0
        for u in users:
            tail = str(u["user_id"] or "").removeprefix("USR-")
            if tail.isdigit():
                top = max(top, int(tail))
        user_id = f"USR-{top + 1:04d}"
        self.repo.append_multi({
            "Users": [{"user_id": user_id, "username": username,
                       "full_name": str(full_name or "").strip(), "role": role,
                       "is_active": True, "created_at": _now()}],
            "Audit_Logs": [self._audit(actor, user_id, f"user added with role {role}")],
        })
        return user_id
