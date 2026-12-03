"""Workflow (DRAFT -> REVIEWED -> FINALIZED) and audit. All data is fake."""
from decimal import Decimal as D

import pytest
from support.statutory_rows import pagibig_rows, philhealth_rows, sss_rows, tax_rows

from payroll.domain.models import Attendance
from payroll.domain.period_calc import semi_monthly_periods
from payroll.domain.status import InvalidTransition
from payroll.repository.excel_repository import ExcelRepository, ImmutableRecord
from payroll.repository.schema import create_workbook
from payroll.services.attendance_service import AttendanceService
from payroll.services.payroll_service import PayrollService
from payroll.services.workflow_service import (
    RequiredConfigUnverified, StalePayroll, WorkflowService,
)

A, B = semi_monthly_periods(2026, 12)
RULE = {
    "rule_id": "R1", "rule_name": "Std", "salary_type": "MONTHLY",
    "working_days_per_month": 26, "hours_per_day": 8, "semi_monthly_allocation": "HALF",
    "absence_deduction_method": "DAILY_RATE", "late_deduction_method": "PER_MINUTE",
    "undertime_deduction_method": "PER_MINUTE", "ot_multiplier": "1.25",
    "nd_multiplier": "0.10", "rest_day_multiplier": "1.30",
    "regular_holiday_multiplier": "2.00", "special_holiday_multiplier": "1.30",
    "verified_by": "HR1", "verified_at": "2026-01-02",
}


def emp_row(eid="EMP-0001"):
    return {
        "employee_id": eid, "last_name": "Test", "first_name": "Fake",
        "salary_type": "MONTHLY", "monthly_salary": 20000, "pay_schedule": "SEMI_MONTHLY",
        "salary_rule_id": "R1", "sss_enabled": True, "philhealth_enabled": True,
        "pagibig_enabled": True, "tax_enabled": True, "is_active": True,
    }


def build(tmp_path, verified=True, rule=None):
    path = tmp_path / "payroll.xlsx"
    create_workbook(path)
    r = ExcelRepository(path, tmp_path / "backups")
    r.append("Employees", emp_row())
    r.append("Salary_Rules", rule or RULE)
    r.append_many("SSS_Table", sss_rows(verified=verified))
    r.append_many("PhilHealth_Table", philhealth_rows(verified=verified))
    r.append_many("PagIBIG_Table", pagibig_rows(verified=verified))
    r.append_many("Tax_Table", tax_rows(verified=verified))
    for p in (A, B):
        AttendanceService(r).save_manual("EMP-0001", p, Attendance(regular_days=D("11")), "hr1")
    return r


@pytest.fixture
def repo(tmp_path):
    return build(tmp_path)


@pytest.fixture
def pid(repo):
    return PayrollService(repo).create_draft("EMP-0001", A, "prep")


def row(repo, pid):
    return next(r for r in repo.read_all("Payroll_Records") if r["payroll_id"] == pid)


def set_sod(repo, value):
    repo.append("Settings", {"key": "segregation_of_duties", "value": value})


def test_draft_to_reviewed_records_reviewer_and_time(repo, pid):
    WorkflowService(repo).review(pid, "rev")
    r = row(repo, pid)
    assert r["status"] == "REVIEWED" and r["reviewed_by"] == "rev" and r["reviewed_at"]


def test_reviewed_to_draft(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    svc.return_to_draft(pid, "rev", "fix hours")
    r = row(repo, pid)
    assert r["status"] == "DRAFT" and not r["reviewed_by"]
    assert "fix hours" in repo.read_all("Audit_Logs")[-1]["details"]


def test_finalize_locks_record(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    svc.finalize(pid, "fin")
    r = row(repo, pid)
    assert r["status"] == "FINALIZED" and r["finalized_by"] == "fin" and r["finalized_at"]
    with pytest.raises(ImmutableRecord):
        repo.update("Payroll_Records", "payroll_id", pid, {"net_pay": 1})
    with pytest.raises(ImmutableRecord):
        PayrollService(repo).recalculate(pid, "x")


def test_second_finalize_rejected(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    svc.finalize(pid, "fin")
    n = len(repo.read_all("Audit_Logs"))
    with pytest.raises(InvalidTransition):
        svc.finalize(pid, "fin")
    assert len(repo.read_all("Audit_Logs")) == n


def test_invalid_transitions_write_nothing(repo, pid):
    svc = WorkflowService(repo)
    n = len(repo.read_all("Audit_Logs"))
    with pytest.raises(InvalidTransition):
        svc.finalize(pid, "fin")  # DRAFT -> FINALIZED
    with pytest.raises(InvalidTransition):
        svc.return_to_draft(pid, "rev")  # DRAFT -> DRAFT
    assert len(repo.read_all("Audit_Logs")) == n and row(repo, pid)["status"] == "DRAFT"
    assert not (repo.backup_dir.exists() and list(repo.backup_dir.iterdir()))


def test_every_transition_writes_audit_with_old_and_new_status(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "u1")
    svc.return_to_draft(pid, "u2", "note")
    svc.review(pid, "u3")
    svc.finalize(pid, "u4")
    logs = repo.read_all("Audit_Logs")[1:]  # first is create_draft
    got = [(l["previous_status"], l["new_status"], l["user_id"]) for l in logs]
    assert got == [("DRAFT", "REVIEWED", "u1"), ("REVIEWED", "DRAFT", "u2"),
                   ("DRAFT", "REVIEWED", "u3"), ("REVIEWED", "FINALIZED", "u4")]
    for l in logs:
        assert l["entity_id"] == pid and l["employee_id"] == "EMP-0001" and l["timestamp"]
        assert l["action"] == "STATUS_CHANGE"
    assert len({l["audit_id"] for l in repo.read_all("Audit_Logs")}) == 5


@pytest.mark.parametrize("sheet", ["SSS_Table", "PhilHealth_Table", "PagIBIG_Table", "Tax_Table"])
def test_unverified_tables_block_finalize(tmp_path, sheet):
    repo = build(tmp_path, verified=True)
    pid = PayrollService(repo).create_draft("EMP-0001", A, "prep")
    WorkflowService(repo).review(pid, "rev")
    # unverify one row of one table
    from openpyxl import load_workbook
    wb = load_workbook(repo.path)
    ws = wb[sheet]
    headers = [c.value for c in ws[1]]
    vb, va = headers.index("verified_by") + 1, headers.index("verified_at") + 1
    ws.cell(row=2, column=vb).value = None
    ws.cell(row=2, column=va).value = None
    wb.save(repo.path)
    n = len(repo.read_all("Audit_Logs"))
    with pytest.raises(RequiredConfigUnverified) as exc:
        WorkflowService(repo).finalize(pid, "fin")
    assert sheet in str(exc.value) and "20000" not in str(exc.value)
    assert row(repo, pid)["status"] == "REVIEWED" and len(repo.read_all("Audit_Logs")) == n
    assert not (repo.backup_dir.exists() and list(repo.backup_dir.iterdir()))


def test_unverified_salary_rule_blocks_finalize(tmp_path):
    rule = {**RULE, "verified_by": None, "verified_at": None}
    repo = build(tmp_path, rule=rule)
    pid = PayrollService(repo).create_draft("EMP-0001", A, "prep")
    WorkflowService(repo).review(pid, "rev")
    with pytest.raises(RequiredConfigUnverified) as exc:
        WorkflowService(repo).finalize(pid, "fin")
    assert "R1" in str(exc.value)
    assert row(repo, pid)["status"] == "REVIEWED"


def test_preparer_cannot_finalize_when_sod_on(repo, pid):
    set_sod(repo, "true")
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    with pytest.raises(PermissionError):
        svc.finalize(pid, "prep")
    assert row(repo, pid)["status"] == "REVIEWED"
    svc.finalize(pid, "fin")
    assert row(repo, pid)["status"] == "FINALIZED"


def test_preparer_can_finalize_when_sod_off(repo, pid):
    set_sod(repo, "false")
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    svc.finalize(pid, "prep")
    assert row(repo, pid)["status"] == "FINALIZED"


def test_sod_defaults_on_when_setting_absent(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    with pytest.raises(PermissionError):
        svc.finalize(pid, "prep")


def test_finalize_creates_backup(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    before = row(repo, pid)["status"]
    svc.finalize(pid, "fin")
    files = list(repo.backup_dir.glob("*.xlsx"))
    assert len(files) == 1
    from openpyxl import load_workbook
    wb = load_workbook(files[0], read_only=True)
    ws = wb["Payroll_Records"]
    hdr = [c for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]
    data = next(ws.iter_rows(min_row=2, max_row=2, values_only=True))
    assert dict(zip(hdr, data))["status"] == before == "REVIEWED"  # backup is pre-finalize
    wb.close()


def test_backup_failure_aborts_finalize(repo, pid, monkeypatch):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    n = len(repo.read_all("Audit_Logs"))

    def boom():
        raise OSError("disk full")
    monkeypatch.setattr(repo, "backup", boom)
    with pytest.raises(OSError):
        svc.finalize(pid, "fin")
    assert row(repo, pid)["status"] == "REVIEWED" and len(repo.read_all("Audit_Logs")) == n


def test_stale_payroll_blocks_review_and_finalize(repo, pid):
    svc = WorkflowService(repo)
    # change attendance after the draft was calculated
    AttendanceService(repo).save_manual("EMP-0001", A, Attendance(regular_days=D("10"), absences=D("1")), "hr1")
    n = len(repo.read_all("Audit_Logs"))
    with pytest.raises(StalePayroll) as exc:
        svc.review(pid, "rev")
    assert "20000" not in str(exc.value)
    assert row(repo, pid)["status"] == "DRAFT" and len(repo.read_all("Audit_Logs")) == n
    PayrollService(repo).recalculate(pid, "prep")
    svc.review(pid, "rev")
    AttendanceService(repo).save_manual("EMP-0001", A, Attendance(regular_days=D("9"), absences=D("2")), "hr1")
    with pytest.raises(StalePayroll):
        svc.finalize(pid, "fin")
    assert row(repo, pid)["status"] == "REVIEWED"
    assert not (repo.backup_dir.exists() and list(repo.backup_dir.iterdir()))


def test_stale_when_stored_money_tampered(repo, pid):
    repo.update("Payroll_Records", "payroll_id", pid, {"net_pay": 1})
    with pytest.raises(StalePayroll):
        WorkflowService(repo).review(pid, "rev")


def test_finalize_with_other_items_and_second_cutoff(repo):
    ps = PayrollService(repo)
    a = ps.create_draft("EMP-0001", A, "prep")
    b = ps.create_draft("EMP-0001", B, "prep")
    ps.set_other_items(a, D("100"), D("50"), "prep")
    ps.recalculate(b, "prep")
    svc = WorkflowService(repo)
    for p in (a, b):
        svc.review(p, "rev")
    svc.finalize(a, "fin")
    svc.finalize(b, "fin")  # b excludes itself, includes finalized a
    assert row(repo, b)["status"] == "FINALIZED"


def test_unknown_payroll(repo):
    with pytest.raises(KeyError):
        WorkflowService(repo).review("NOPE", "rev")
