"""Workflow (DRAFT -> REVIEWED -> FINALIZED) and audit. All data is fake."""
from decimal import Decimal as D

import pytest
from support.statutory_rows import pagibig_rows, philhealth_rows, sss_rows, tax_rows

from payroll.domain.models import Attendance
from payroll.domain.period_calc import semi_monthly_periods
from payroll.domain.status import InvalidTransition
from payroll.repository.excel_repository import ExcelRepository, ImmutableRecord, StaleWrite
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
        repo.update("Payroll_Records", "payroll_id", pid, {"sss_er": 1})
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
    # unverify every row of one table
    from openpyxl import load_workbook
    wb = load_workbook(repo.path)
    ws = wb[sheet]
    headers = [c.value for c in ws[1]]
    vb, va = headers.index("verified_by") + 1, headers.index("verified_at") + 1
    for r in range(2, ws.max_row + 1):
        ws.cell(row=r, column=vb).value = None
        ws.cell(row=r, column=va).value = None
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


# ---- fix round 1 ------------------------------------------------------------
def _edit_table(repo, sheet, fn):
    from openpyxl import load_workbook
    wb = load_workbook(repo.path)
    ws = wb[sheet]
    h = [c.value for c in ws[1]]
    for r in range(2, ws.max_row + 1):
        fn(ws, r, h)
    wb.save(repo.path)


def _reviewed(repo):
    pid = PayrollService(repo).create_draft("EMP-0001", A, "prep")
    WorkflowService(repo).review(pid, "rev")
    return pid


def test_tax_check_filters_period_type_before_latest_group(tmp_path):
    from datetime import date
    repo = build(tmp_path)
    # newer verified MONTHLY group; older SEMI_MONTHLY group (the one used) unverified
    extra = [{**r, "period_type": "MONTHLY", "effective_from": date(2026, 6, 1)}
             for r in tax_rows(verified=True)]
    def unver(ws, r, h):
        if ws.cell(row=r, column=h.index("period_type") + 1).value == "SEMI_MONTHLY":
            ws.cell(row=r, column=h.index("verified_by") + 1).value = None
    _edit_table(repo, "Tax_Table", unver)
    repo.append_many("Tax_Table", extra)
    pid = PayrollService(repo).create_draft("EMP-0001", A, "prep")
    WorkflowService(repo).review(pid, "rev")
    with pytest.raises(RequiredConfigUnverified):
        WorkflowService(repo).finalize(pid, "fin")


def test_tax_unverified_other_period_type_does_not_block(tmp_path):
    repo = build(tmp_path)
    def unver(ws, r, h):
        if ws.cell(row=r, column=h.index("period_type") + 1).value != "SEMI_MONTHLY":
            ws.cell(row=r, column=h.index("verified_by") + 1).value = None
    _edit_table(repo, "Tax_Table", unver)
    pid = _reviewed(repo)
    WorkflowService(repo).finalize(pid, "fin")
    assert row(repo, pid)["status"] == "FINALIZED"


@pytest.mark.parametrize("by,at", [
    ("   ", "2026-01-02"), ("HR1", "   "), ("HR1", "TODO"), ("HR1", "no"), ("HR1", 0),
    ("HR1", "2999-01-01"),
])
def test_garbage_verification_blocks(tmp_path, by, at):
    repo = build(tmp_path)
    pid = _reviewed(repo)
    def bad(ws, r, h):
        ws.cell(row=r, column=h.index("verified_by") + 1).value = by
        ws.cell(row=r, column=h.index("verified_at") + 1).value = at
    _edit_table(repo, "SSS_Table", bad)
    with pytest.raises(RequiredConfigUnverified):
        WorkflowService(repo).finalize(pid, "fin")


def test_superseded_unverified_group_does_not_block_but_in_force_does(tmp_path):
    from datetime import date
    repo = build(tmp_path)
    def end_old(ws, r, h):
        ws.cell(row=r, column=h.index("verified_by") + 1).value = None
        ws.cell(row=r, column=h.index("effective_to") + 1).value = date(2025, 12, 31)
    _edit_table(repo, "SSS_Table", end_old)
    repo.append_many("SSS_Table", sss_rows(date(2026, 1, 1), verified=True))
    pid = _reviewed(repo)
    WorkflowService(repo).finalize(pid, "fin")  # old group superseded, not blocking
    repo2 = build(tmp_path / "b")
    repo2.append_many("SSS_Table", sss_rows(date(2026, 1, 1), verified=False))
    pid2 = _reviewed(repo2)
    with pytest.raises(RequiredConfigUnverified):
        WorkflowService(repo2).finalize(pid2, "fin")


def test_repo_expected_mismatch_writes_nothing(repo, pid):
    n = len(repo.read_all("Audit_Logs"))
    with pytest.raises(StaleWrite):
        repo.update_and_append("Payroll_Records", "payroll_id", pid, {"status": "REVIEWED"},
                               {"Audit_Logs": [{"audit_id": "X"}]},
                               expected={"status": "REVIEWED"})
    assert row(repo, pid)["status"] == "DRAFT" and len(repo.read_all("Audit_Logs")) == n
    repo.update_and_append("Payroll_Records", "payroll_id", pid, {"status": "REVIEWED"}, {},
                           expected={"status": "DRAFT"})
    assert row(repo, pid)["status"] == "REVIEWED"


def test_repo_update_none_clears_cell(repo, pid):
    repo.update("Payroll_Records", "payroll_id", pid, {"reviewed_by": "x"})
    repo.update("Payroll_Records", "payroll_id", pid, {"reviewed_by": None})
    assert row(repo, pid)["reviewed_by"] in (None, "")


def test_return_to_draft_clears_reviewer(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    svc.return_to_draft(pid, "rev")
    r = row(repo, pid)
    assert r["reviewed_by"] is None and r["reviewed_at"] is None


def test_finalize_fails_if_row_changes_during_backup(repo, pid, monkeypatch):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    real = repo.backup
    def sneaky():
        path = real()
        repo.update("Payroll_Records", "payroll_id", pid, {"status": "DRAFT"})
        return path
    monkeypatch.setattr(repo, "backup", sneaky)
    n = len(repo.read_all("Audit_Logs"))
    with pytest.raises(StaleWrite):
        svc.finalize(pid, "fin")
    assert row(repo, pid)["status"] == "DRAFT" and len(repo.read_all("Audit_Logs")) == n


def test_sod_casefold_and_blank_preparer(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    with pytest.raises(PermissionError):
        svc.finalize(pid, "  PREP ")
    repo.update("Payroll_Records", "payroll_id", pid, {"created_by": None})
    with pytest.raises(PermissionError):
        svc.finalize(pid, "fin")
    set_sod(repo, "no")
    svc.finalize(pid, "fin")


@pytest.mark.parametrize("user", ["", "   ", None])
def test_blank_user_rejected(repo, pid, user):
    svc = WorkflowService(repo)
    n = len(repo.read_all("Audit_Logs"))
    with pytest.raises(ValueError):
        svc.review(pid, user)
    svc.review(pid, "rev")
    with pytest.raises(ValueError):
        svc.return_to_draft(pid, user)
    with pytest.raises(ValueError):
        svc.finalize(pid, user)
    assert len(repo.read_all("Audit_Logs")) == n + 1 and row(repo, pid)["status"] == "REVIEWED"


def test_second_finalize_takes_no_backup(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    svc.finalize(pid, "fin")
    with pytest.raises(InvalidTransition):
        svc.finalize(pid, "fin")
    assert len(list(repo.backup_dir.glob("*.xlsx"))) == 1


@pytest.mark.parametrize("status", ["FINALIZED", "ADJUSTED"])
def test_review_and_return_on_locked_rows_raise(repo, pid, status):
    repo.update("Payroll_Records", "payroll_id", pid,
                {"status": "ADJUSTED"} if status == "ADJUSTED" else {"status": "FINALIZED"})
    n = len(repo.read_all("Audit_Logs"))
    svc = WorkflowService(repo)
    with pytest.raises(InvalidTransition):
        svc.review(pid, "rev")
    with pytest.raises(InvalidTransition):
        svc.return_to_draft(pid, "rev")
    assert row(repo, pid)["status"] == status and len(repo.read_all("Audit_Logs")) == n


def test_missing_employee_clear_error(repo, pid):
    svc = WorkflowService(repo)
    svc.review(pid, "rev")
    _edit_table(repo, "Employees", lambda ws, r, h: ws.cell(
        row=r, column=h.index("employee_id") + 1).__setattr__("value", "EMP-9999"))
    with pytest.raises(KeyError) as exc:
        svc.finalize(pid, "fin")
    assert "EMP-0001" not in str(exc.value)
