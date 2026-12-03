"""Payroll creation/calculation service. All data is fake."""
from decimal import Decimal as D

import pytest
from support.statutory_rows import pagibig_rows, philhealth_rows, sss_rows, tax_rows

from payroll.domain.models import Attendance
from payroll.domain.period_calc import semi_monthly_periods
from payroll.repository.excel_repository import ExcelRepository, ImmutableRecord
from payroll.repository.schema import SHEETS, create_workbook
from payroll.services.attendance_service import AttendanceService
from payroll.services.payroll_service import (
    DuplicatePayroll, MissingAttendance, NotDraft, PayrollService,
)

A, B = semi_monthly_periods(2026, 12)
RULE = {
    "rule_id": "R1", "rule_name": "Std", "salary_type": "MONTHLY",
    "working_days_per_month": 26, "hours_per_day": 8, "semi_monthly_allocation": "HALF",
    "absence_deduction_method": "DAILY_RATE", "late_deduction_method": "PER_MINUTE",
    "undertime_deduction_method": "PER_MINUTE", "ot_multiplier": "1.25",
    "nd_multiplier": "0.10", "rest_day_multiplier": "1.30",
    "regular_holiday_multiplier": "2.00", "special_holiday_multiplier": "1.30",
}


def emp_row(eid="EMP-0001", **kw):
    row = {
        "employee_id": eid, "last_name": "Test", "first_name": "Fake",
        "salary_type": "MONTHLY", "monthly_salary": 20000, "pay_schedule": "SEMI_MONTHLY",
        "salary_rule_id": "R1", "sss_enabled": True, "philhealth_enabled": True,
        "pagibig_enabled": True, "tax_enabled": True, "is_active": True,
    }
    row.update(kw)
    return row


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "payroll.xlsx"
    create_workbook(path)
    r = ExcelRepository(path, tmp_path / "backups")
    r.append("Employees", emp_row())
    r.append("Employees", emp_row("EMP-0002"))
    r.append("Salary_Rules", RULE)
    r.append_many("SSS_Table", sss_rows())
    r.append_many("PhilHealth_Table", philhealth_rows())
    r.append_many("PagIBIG_Table", pagibig_rows())
    r.append_many("Tax_Table", tax_rows())
    att = AttendanceService(r)
    for eid in ("EMP-0001", "EMP-0002"):
        for p in (A, B):
            att.save_manual(eid, p, Attendance(regular_days=D("11")), "hr1")
    return r


def rows(repo, eid="EMP-0001"):
    return [r for r in repo.read_all("Payroll_Records") if r["employee_id"] == eid]


def test_create_draft_default_status(repo):
    pid = PayrollService(repo).create_draft("EMP-0001", A, "hr1")
    assert pid == "PAY-2026-12-A-0001"
    row = rows(repo)[0]
    assert row["status"] == "DRAFT" and row["payroll_id"] == pid
    assert row["created_by"] == "hr1" and row["created_at"]
    assert row["attendance_id"] == "ATT-000001"
    assert row["schedule"] == "SEMI_MONTHLY" and row["salary_type"] == "MONTHLY"
    assert D(str(row["net_pay"])) == D(str(row["gross_salary"])) - D(str(row["total_deductions"]))
    assert D(str(row["sss_er"])) > 0  # employer share kept separately
    audit = repo.read_all("Audit_Logs")
    assert len(audit) == 1
    assert audit[0]["entity_id"] == pid and audit[0]["new_status"] == "DRAFT"
    assert audit[0]["user_id"] == "hr1" and audit[0]["employee_id"] == "EMP-0001"


def test_duplicate_employee_period_rejected(repo):
    svc = PayrollService(repo)
    svc.create_draft("EMP-0001", A, "hr1")
    before = len(repo.read_all("Payroll_Records")), len(repo.read_all("Audit_Logs"))
    with pytest.raises(DuplicatePayroll):
        svc.create_draft("EMP-0001", A, "hr1")
    assert (len(repo.read_all("Payroll_Records")), len(repo.read_all("Audit_Logs"))) == before
    svc.create_draft("EMP-0002", A, "hr1")  # other employee is fine


def test_semi_monthly_two_records_per_month(repo):
    svc = PayrollService(repo)
    a = svc.create_draft("EMP-0001", A, "hr1")
    b = svc.create_draft("EMP-0001", B, "hr1")
    assert (a, b) == ("PAY-2026-12-A-0001", "PAY-2026-12-B-0001")
    assert len(rows(repo)) == 2


def test_recalculate_only_in_draft(repo):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "hr1")
    assert svc.recalculate(pid, "hr1").net_pay > 0
    for status in ("REVIEWED", "FINALIZED"):
        repo.update("Payroll_Records", "payroll_id", pid, {"status": status})
        with pytest.raises(NotDraft) as exc:
            svc.recalculate(pid, "hr1")
        assert "20000" not in str(exc.value)
        with pytest.raises(NotDraft):
            svc.set_other_items(pid, D("1"), D("1"), "hr1")
    assert issubclass(NotDraft, ImmutableRecord)


def test_sss_total_across_cutoffs_equals_monthly(repo):
    svc = PayrollService(repo)
    a = svc.create_draft("EMP-0001", A, "hr1")
    b = svc.create_draft("EMP-0001", B, "hr1")
    svc.recalculate(a, "hr1")  # recalculating cutoff 1 must not disturb the total
    svc.recalculate(b, "hr1")
    by_id = {r["payroll_id"]: r for r in rows(repo)}
    for col, monthly in (("sss_ee", "1000"), ("sss_er", "2000")):
        total = sum(D(str(by_id[p][col])) for p in (a, b))
        assert total == D(monthly)
    assert D(str(by_id[a]["sss_ee"])) == D("500")


def test_missing_attendance_blocks_calculation(repo):
    with pytest.raises(MissingAttendance) as exc:
        PayrollService(repo).create_draft("EMP-0001", semi_monthly_periods(2027, 1)[0], "hr1")
    assert "20000" not in str(exc.value)
    assert repo.read_all("Payroll_Records") == [] and repo.read_all("Audit_Logs") == []


def test_set_other_items_recalculates_and_stores(repo):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "hr1")
    base = D(str(rows(repo)[0]["gross_salary"]))
    svc.set_other_items(pid, D("500.00"), D("100.00"), "hr2")
    row = rows(repo)[0]
    assert D(str(row["other_earnings"])) == D("500") and D(str(row["other_deductions"])) == D("100")
    assert D(str(row["gross_salary"])) == base + D("500")
    # a later recalculation keeps the stored other items
    assert svc.recalculate(pid, "hr1").other_earnings == D("500.00")


def test_set_other_items_rejects_negative(repo):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "hr1")
    with pytest.raises(ValueError):
        svc.set_other_items(pid, D("-1"), D("0"), "hr1")


def test_unknown_payroll_id(repo):
    with pytest.raises(KeyError):
        PayrollService(repo).recalculate("PAY-NOPE", "hr1")


def test_audit_columns_exist():
    assert {"previous_status", "new_status", "details"} <= set(SHEETS["Audit_Logs"])
