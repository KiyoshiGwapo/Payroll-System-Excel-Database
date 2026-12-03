from decimal import Decimal as D

import pytest

from payroll.domain.models import Attendance
from payroll.domain.period_calc import semi_monthly_periods
from payroll.repository.excel_repository import ExcelRepository
from payroll.repository.schema import create_workbook
from payroll.services.attendance_service import AttendanceService, PeriodLocked

PERIOD = semi_monthly_periods(2026, 12)[0]  # 15 days


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "payroll.xlsx"
    create_workbook(path)
    return ExcelRepository(path, tmp_path / "backups")


def test_save_and_get(repo):
    svc = AttendanceService(repo)
    att = Attendance(regular_days=D("11"), ot_hours=D("2.5"), late_minutes=D("15"))
    aid = svc.save_manual("EMP-0001", PERIOD, att, "hr1")
    assert aid == "ATT-000001"
    assert svc.get("EMP-0001", PERIOD.period_id) == att
    assert svc.get("EMP-0002", PERIOD.period_id) is None
    row = repo.read_all("Attendance_Records")[0]
    assert row["source"] == "MANUAL" and row["created_by"] == "hr1"


def test_edit_existing_replaces_not_duplicates(repo):
    svc = AttendanceService(repo)
    a1 = svc.save_manual("EMP-0001", PERIOD, Attendance(regular_days=D("10")), "hr1")
    a2 = svc.save_manual("EMP-0001", PERIOD, Attendance(regular_days=D("12")), "hr2")
    assert a1 == a2
    rows = repo.read_all("Attendance_Records")
    assert len(rows) == 1
    assert rows[0]["updated_by"] == "hr2" and rows[0]["created_by"] == "hr1"
    assert svc.get("EMP-0001", PERIOD.period_id).regular_days == D("12")
    svc.save_manual("EMP-0002", PERIOD, Attendance(regular_days=D("5")), "hr1")
    assert len(repo.read_all("Attendance_Records")) == 2


def test_days_beyond_period_length_rejected(repo):
    svc = AttendanceService(repo)
    with pytest.raises(ValueError, match="period"):
        svc.save_manual("EMP-0001", PERIOD, Attendance(regular_days=D("16")), "hr1")
    with pytest.raises(ValueError):
        svc.save_manual(
            "EMP-0001", PERIOD, Attendance(regular_days=D("10"), absences=D("6")), "hr1"
        )
    assert repo.read_all("Attendance_Records") == []


@pytest.mark.parametrize("status", ["FINALIZED", "ADJUSTED"])
def test_finalized_period_locked(repo, status):
    repo.append(
        "Payroll_Records",
        {"payroll_id": "P1", "employee_id": "EMP-0001", "period_id": PERIOD.period_id,
         "status": status, "net_pay": 12345},
    )
    svc = AttendanceService(repo)
    with pytest.raises(PeriodLocked) as exc:
        svc.save_manual("EMP-0001", PERIOD, Attendance(regular_days=D("10")), "hr1")
    assert "12345" not in str(exc.value)
    assert repo.read_all("Attendance_Records") == []
    # other employees and draft payroll are not locked
    svc.save_manual("EMP-0002", PERIOD, Attendance(regular_days=D("10")), "hr1")


def test_draft_payroll_does_not_lock(repo):
    repo.append(
        "Payroll_Records",
        {"payroll_id": "P1", "employee_id": "EMP-0001", "period_id": PERIOD.period_id,
         "status": "DRAFT"},
    )
    AttendanceService(repo).save_manual("EMP-0001", PERIOD, Attendance(regular_days=D("10")), "hr1")
