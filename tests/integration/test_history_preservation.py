"""Deletion guard and history preservation. All data is fake."""
import hashlib
from decimal import Decimal as D

import pytest
from fixtures.make_fixtures import MAPPING, make_import_file
from test_workflow_service import A, B, build

from payroll.domain.models import Attendance
from payroll.domain.status import InvalidTransition
from payroll.repository.excel_repository import ImmutableRecord, StaleWrite, WorkbookLocked
from payroll.services.adjustment_service import AdjustmentService
from payroll.services.attendance_service import AttendanceService, PeriodLocked
from payroll.services.import_service import confirm, validate
from payroll.services.payroll_service import NotDraft, PayrollService
from payroll.services.workflow_service import StalePayroll, WorkflowService


@pytest.fixture
def repo(tmp_path):
    return build(tmp_path)


def finalize(repo, period=A):
    p = PayrollService(repo).create_draft("EMP-0001", period, "prep")
    wf = WorkflowService(repo)
    wf.review(p, "rev")
    wf.finalize(p, "fin")
    return p


def prow(repo, pid):
    return next(r for r in repo.read_all("Payroll_Records") if r["payroll_id"] == pid)


def digest(repo):
    return hashlib.sha256(repo.path.read_bytes()).hexdigest()


def test_finalized_survives_attendance_import_for_same_period(repo, tmp_path):
    pid = finalize(repo)
    before = (prow(repo, pid), repo.read_all("Attendance_Records"))
    f = make_import_file(tmp_path / "in.xlsx", [["EMP-0001", 5, 0, 0]])
    rep = validate(f, MAPPING, A, repo)
    assert rep.rows_ok == 0 and rep.errors
    with pytest.raises(ValueError):
        confirm(rep, "hr")
    with pytest.raises(PeriodLocked):
        AttendanceService(repo).save_manual("EMP-0001", A, Attendance(regular_days=D("3")), "hr")
    assert (prow(repo, pid), repo.read_all("Attendance_Records")) == before


def test_finalized_survives_recalculate_attempt(repo):
    pid = finalize(repo)
    before = prow(repo, pid)
    svc = PayrollService(repo)
    with pytest.raises(NotDraft):
        svc.recalculate(pid, "hr")
    with pytest.raises(NotDraft):
        svc.set_other_items(pid, D("1.00"), D("0.00"), "hr")
    assert prow(repo, pid) == before


def test_finalized_survives_table_change(repo):
    pid = finalize(repo)
    before = prow(repo, pid)
    sss_before = len(repo.read_all("SSS_Table"))
    fresh = PayrollService(repo).recompute(pid).sss_ee
    for r in repo.read_all("SSS_Table"):  # change every SSS bracket's EE share
        repo.update("SSS_Table", "msc", r["msc"], {"ee_share": D("1.00")})
    assert PayrollService(repo).recompute(pid).sss_ee != fresh  # table change is real
    assert len(repo.read_all("SSS_Table")) == sss_before
    assert prow(repo, pid) == before
    # the stale check is read-only for finalized rows, and workflow cannot rewrite them
    with pytest.raises(InvalidTransition):
        WorkflowService(repo).finalize(pid, "other")
    with pytest.raises(InvalidTransition):
        WorkflowService(repo).review(pid, "other")
    assert prow(repo, pid) == before
    # a fresh draft for the other cutoff does not touch the finalized row either
    PayrollService(repo).create_draft("EMP-0001", B, "prep")
    assert prow(repo, pid) == before


def test_finalized_cannot_be_deleted(repo):
    pid = finalize(repo)
    before = digest(repo)
    with pytest.raises(ImmutableRecord):
        PayrollService(repo).delete_draft(pid, "hr")
    with pytest.raises(ImmutableRecord):
        repo.delete_row_and_append("Payroll_Records", "payroll_id", pid, {})
    assert digest(repo) == before and prow(repo, pid)["status"] == "FINALIZED"


def test_history_shows_original_plus_adjustments(repo):
    pid = finalize(repo)
    orig = D(str(prow(repo, pid)["basic_salary"]))
    svc = AdjustmentService(repo)
    svc.add_adjustment(pid, "basic_salary", D("100.00"), "r", "d", "adj")
    svc.add_adjustment(pid, "basic_salary", D("-25.00"), "r", "d", "adj")
    assert D(str(prow(repo, pid)["basic_salary"])) == orig  # original kept
    assert len(svc.list_adjustments(pid)) == 2
    assert svc.effective_value(pid, "basic_salary") == orig + D("75.00")  # no double count
    with pytest.raises(ImmutableRecord):
        PayrollService(repo).delete_draft(pid, "hr")  # ADJUSTED
    assert len(repo.read_all("Payroll_Adjustments")) == 2


# ---- delete_draft ---------------------------------------------------------
def test_delete_draft_removes_row_and_audits_atomically(repo):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "prep")
    other = svc.create_draft("EMP-0001", B, "prep")
    n = len(repo.read_all("Audit_Logs"))
    svc.delete_draft(pid, "hr")
    ids = [r["payroll_id"] for r in repo.read_all("Payroll_Records")]
    assert ids == [other]
    logs = repo.read_all("Audit_Logs")
    assert len(logs) == n + 1
    a = logs[-1]
    assert (a["action"], a["entity"], a["entity_id"], a["employee_id"]) == (
        "DELETE_DRAFT", "PAYROLL", pid, "EMP-0001")
    assert (a["previous_status"], a["new_status"], a["user_id"]) == ("DRAFT", "DELETED", "hr")
    assert a["timestamp"]
    assert "net_pay" not in str(a["details"] or "")


def test_deleted_draft_no_longer_counts_toward_already_deducted(repo):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "prep")
    svc.delete_draft(pid, "hr")
    again = svc.create_draft("EMP-0001", A, "prep")
    assert prow(repo, again)["status"] == "DRAFT"


@pytest.mark.parametrize("stage", ["REVIEWED", "FINALIZED", "ADJUSTED"])
def test_delete_draft_refuses_non_draft(repo, stage):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "prep")
    wf = WorkflowService(repo)
    wf.review(pid, "rev")
    if stage != "REVIEWED":
        wf.finalize(pid, "fin")
    if stage == "ADJUSTED":
        AdjustmentService(repo).add_adjustment(pid, "basic_salary", D("1.00"), "r", "d", "adj")
    before = digest(repo)
    with pytest.raises(ImmutableRecord):
        svc.delete_draft(pid, "hr")
    with pytest.raises(ImmutableRecord):
        repo.delete_row_and_append("Payroll_Records", "payroll_id", pid, {})
    assert digest(repo) == before


@pytest.mark.parametrize("user", ["", "  ", None])
def test_delete_draft_requires_user(repo, user):
    pid = PayrollService(repo).create_draft("EMP-0001", A, "prep")
    before = digest(repo)
    with pytest.raises(ValueError):
        PayrollService(repo).delete_draft(pid, user)
    assert digest(repo) == before


def test_delete_draft_missing(repo):
    with pytest.raises(KeyError):
        PayrollService(repo).delete_draft("PAY-NOPE", "hr")


def test_delete_draft_stale_status_writes_nothing(repo, monkeypatch):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "prep")
    real = PayrollService._payroll_row

    def racing(self, payroll_id):
        r = real(self, payroll_id)
        repo.update_and_append("Payroll_Records", "payroll_id", payroll_id,
                               {"status": "REVIEWED"}, {})
        return r
    monkeypatch.setattr(PayrollService, "_payroll_row", racing)
    with pytest.raises(StaleWrite):
        svc.delete_draft(pid, "hr")
    assert prow(repo, pid)["status"] == "REVIEWED"


def test_delete_draft_workbook_locked(repo):
    pid = PayrollService(repo).create_draft("EMP-0001", A, "prep")
    repo._lock_path().write_text("x")
    before = digest(repo)
    with pytest.raises(WorkbookLocked):
        PayrollService(repo).delete_draft(pid, "hr")
    assert digest(repo) == before


# ---- repository-level guard ------------------------------------------------
def test_repo_refuses_delete_on_append_only_sheets(repo):
    pid = finalize(repo)
    AdjustmentService(repo).add_adjustment(pid, "basic_salary", D("1.00"), "r", "d", "adj")
    before = digest(repo)
    for sheet, col, key in (
        ("Payroll_Adjustments", "adjustment_id", repo.read_all("Payroll_Adjustments")[0]["adjustment_id"]),
        ("Audit_Logs", "audit_id", repo.read_all("Audit_Logs")[0]["audit_id"]),
    ):
        with pytest.raises(ImmutableRecord):
            repo.delete_row_and_append(sheet, col, key, {})
    assert digest(repo) == before


def test_repo_refuses_delete_on_other_sheets_and_unknown_column(repo):
    before = digest(repo)
    with pytest.raises(ImmutableRecord):
        repo.delete_row_and_append("Employees", "employee_id", "EMP-0001", {})
    with pytest.raises(ValueError):
        repo.delete_row_and_append("Payroll_Records", "nope", "x", {})
    assert digest(repo) == before
