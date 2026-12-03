"""Create a DEMO workbook with fake employees, only inside 'Temporary Files/'.

    python -m scripts.seed_demo [--name demo_payroll.xlsx]
    python -m payroll.main --db "Temporary Files/demo_payroll.xlsx"

Demo users: staff (HR_STAFF), boss (HR_APPROVER), admin (ADMIN). All people are fake.
The demo tables are marked verified by "DEMO-ONLY" so the whole flow can be tried; real
data must never be verified this way.
"""
import argparse
import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from payroll import config  # noqa: E402
from payroll.domain.models import Attendance  # noqa: E402
from payroll.domain.period_calc import semi_monthly_periods  # noqa: E402
from payroll.repository.excel_repository import ExcelRepository  # noqa: E402
from payroll.repository.schema import create_workbook  # noqa: E402
from payroll.services.attendance_service import AttendanceService  # noqa: E402
from scripts.seed_config import seed_config  # noqa: E402

USERS = (("staff", "Demo Staff", "HR_STAFF"), ("boss", "Demo Approver", "HR_APPROVER"),
         ("admin", "Demo Admin", "ADMIN"))

EMPLOYEES = (
    {"employee_id": "EMP-0001", "last_name": "Dela Cruz", "first_name": "Juan",
     "position": "Clerk", "department": "Admin", "salary_type": "MONTHLY",
     "monthly_salary": D("24000"), "pay_schedule": "SEMI_MONTHLY", "salary_rule_id": "RULE-MONTHLY"},
    {"employee_id": "EMP-0002", "last_name": "Santos", "first_name": "Maria",
     "position": "Packer", "department": "Warehouse", "salary_type": "DAILY",
     "daily_rate": D("610"), "pay_schedule": "SEMI_MONTHLY", "salary_rule_id": "RULE-DAILY"},
    {"employee_id": "EMP-0003", "last_name": "Reyes", "first_name": "Pedro",
     "position": "Supervisor", "department": "Admin", "salary_type": "MONTHLY",
     "monthly_salary": D("40000"), "pay_schedule": "MONTHLY", "salary_rule_id": "RULE-MONTHLY"},
)


def safe_target(name: str) -> Path:
    """Demo workbooks may only live directly in 'Temporary Files/'."""
    if Path(name).name != name or not name.lower().endswith(".xlsx"):
        raise ValueError("Demo name must be a plain .xlsx file name.")
    return config.TEMP_DIR / name


def build_demo(path: Path, backup_dir: Path | None = None) -> ExcelRepository:
    create_workbook(path)
    repo = ExcelRepository(path, backup_dir or path.parent / "demo_backups")
    seed_config(repo, demo_verified_by="DEMO-ONLY")
    for n, (username, full, role) in enumerate(USERS, 1):
        repo.append("Users", {"user_id": f"USR-{n:04d}", "username": username,
                              "full_name": full, "role": role, "is_active": True})
    for e in EMPLOYEES:
        repo.append("Employees", {
            **e, "sss_enabled": True, "philhealth_enabled": True, "pagibig_enabled": True,
            "tax_enabled": True, "date_hired": date(2024, 1, 15), "is_active": True})
    att = AttendanceService(repo)
    a, b = semi_monthly_periods(date.today().year, date.today().month)
    att.save_manual("EMP-0001", a, Attendance(regular_days=D("11"), ot_hours=D("2")), "staff")
    att.save_manual("EMP-0002", a, Attendance(regular_days=D("11"), late_minutes=D("15")), "staff")
    return repo


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--name", default="demo_payroll.xlsx")
    args = ap.parse_args(argv)
    target = safe_target(args.name)
    if target.exists():
        print(f"Demo already exists, nothing changed: {target}")
        return 0
    build_demo(target)
    print(f"Demo workbook created: {target}")
    print("Users: staff, boss, admin. Run: python -m payroll.main --db \"Temporary Files/" + args.name + "\"")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
