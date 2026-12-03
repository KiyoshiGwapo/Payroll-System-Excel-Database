import pytest

from payroll.repository.excel_repository import ExcelRepository, ImmutableRecord
from payroll.repository.schema import create_workbook


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "payroll.xlsx"
    create_workbook(path)
    return ExcelRepository(path, tmp_path / "backups")


def _add(repo, pid, status, gross=1000):
    repo.append(
        "Payroll_Records",
        {"payroll_id": pid, "status": status, "gross_salary": gross},
    )


def _row(repo, pid):
    return next(r for r in repo.read_all("Payroll_Records") if r["payroll_id"] == pid)


def test_finalized_amount_cannot_change(repo):
    _add(repo, "P1", "FINALIZED")
    with pytest.raises(ImmutableRecord):
        repo.update("Payroll_Records", "payroll_id", "P1", {"gross_salary": 9999})
    assert _row(repo, "P1")["gross_salary"] == 1000


def test_finalized_can_become_adjusted(repo):
    _add(repo, "P1", "FINALIZED")
    repo.update("Payroll_Records", "payroll_id", "P1", {"status": "ADJUSTED"})
    assert _row(repo, "P1")["status"] == "ADJUSTED"


def test_adjusted_can_stay_adjusted(repo):
    _add(repo, "P1", "ADJUSTED")
    repo.update("Payroll_Records", "payroll_id", "P1", {"status": "ADJUSTED"})
    assert _row(repo, "P1")["status"] == "ADJUSTED"


@pytest.mark.parametrize("stored", ["FINALIZED", "ADJUSTED"])
@pytest.mark.parametrize(
    "changes",
    [
        {"status": "ADJUSTED", "gross_salary": 5},
        {"status": "FINALIZED"},
        {"status": "DRAFT"},
        {"status": "REVIEWED"},
    ],
)
def test_finalized_status_with_extra_change_rejected(repo, stored, changes):
    _add(repo, "P1", stored)
    with pytest.raises(ImmutableRecord):
        repo.update("Payroll_Records", "payroll_id", "P1", changes)
    assert _row(repo, "P1")["status"] == stored
    assert _row(repo, "P1")["gross_salary"] == 1000


def test_draft_and_reviewed_updates_still_allowed(repo):
    _add(repo, "P1", "DRAFT")
    repo.update("Payroll_Records", "payroll_id", "P1", {"gross_salary": 1200})
    repo.update("Payroll_Records", "payroll_id", "P1", {"status": "REVIEWED"})
    repo.update(
        "Payroll_Records", "payroll_id", "P1",
        {"status": "FINALIZED", "finalized_by": "U1"},
    )
    row = _row(repo, "P1")
    assert row["gross_salary"] == 1200
    assert row["status"] == "FINALIZED"
    assert row["finalized_by"] == "U1"


def test_audit_log_update_rejected(repo):
    repo.append("Audit_Logs", {"audit_id": "A1", "action": "LOGIN"})
    with pytest.raises(ImmutableRecord):
        repo.update("Audit_Logs", "audit_id", "A1", {"action": "TAMPERED"})
    assert repo.read_all("Audit_Logs")[0]["action"] == "LOGIN"


def test_payroll_adjustments_update_rejected(repo):
    repo.append("Payroll_Adjustments", {"adjustment_id": "J1", "reason": "x"})
    with pytest.raises(ImmutableRecord):
        repo.update("Payroll_Adjustments", "adjustment_id", "J1", {"reason": "y"})
    assert repo.read_all("Payroll_Adjustments")[0]["reason"] == "x"


def test_rejected_update_leaves_file_unchanged(repo):
    _add(repo, "P1", "FINALIZED")
    repo.append("Audit_Logs", {"audit_id": "A1", "action": "LOGIN"})
    before = repo.path.read_bytes()
    with pytest.raises(ImmutableRecord):
        repo.update("Payroll_Records", "payroll_id", "P1", {"gross_salary": 1})
    with pytest.raises(ImmutableRecord):
        repo.update("Audit_Logs", "audit_id", "A1", {"action": "X"})
    assert repo.path.read_bytes() == before


def test_missing_key_still_key_error(repo):
    with pytest.raises(KeyError):
        repo.update("Payroll_Records", "payroll_id", "NOPE", {"status": "DRAFT"})


def test_finalized_delete_not_possible(repo):
    public = [n for n in dir(repo) if not n.startswith("_")]
    # the only deletion path is the DRAFT-only, audited delete_row_and_append
    assert [n for n in public if n.startswith(("delete", "remove"))] == ["delete_row_and_append"]


@pytest.mark.parametrize("stored", ["finalized", "Finalized", "FINALIZED ", " adjusted"])
def test_stored_status_is_normalized(repo, stored):
    _add(repo, "P1", stored)
    with pytest.raises(ImmutableRecord):
        repo.update("Payroll_Records", "payroll_id", "P1", {"gross_salary": 9999})
    assert _row(repo, "P1")["gross_salary"] == 1000


def test_finalized_key_column_change_rejected(repo):
    _add(repo, "P1", "FINALIZED")
    with pytest.raises(ImmutableRecord):
        repo.update("Payroll_Records", "payroll_id", "P1", {"payroll_id": "P2"})
    assert _row(repo, "P1")["status"] == "FINALIZED"


def test_enum_status_adjusted_accepted(repo):
    from payroll.domain.status import Status

    _add(repo, "P1", "FINALIZED")
    repo.update("Payroll_Records", "payroll_id", "P1", {"status": Status.ADJUSTED})
    assert _row(repo, "P1")["status"] == "ADJUSTED"


def _count_saves(repo, monkeypatch):
    calls = []
    original = repo._save_atomic
    monkeypatch.setattr(repo, "_save_atomic", lambda wb: (calls.append(1), original(wb))[1])
    return calls


def test_update_and_append_is_one_save(repo, monkeypatch):
    _add(repo, "P1", "DRAFT")
    calls = _count_saves(repo, monkeypatch)
    repo.update_and_append(
        "Payroll_Records", "payroll_id", "P1", {"gross_salary": 5},
        {"Audit_Logs": [{"audit_id": "A1", "action": "EDIT"}]},
    )
    assert len(calls) == 1
    assert _row(repo, "P1")["gross_salary"] == 5
    assert repo.read_all("Audit_Logs")[0]["audit_id"] == "A1"


def test_update_and_append_failure_changes_nothing(repo, monkeypatch):
    _add(repo, "P1", "DRAFT")
    # unknown key, bad audit column, and failing save all leave both sheets unchanged
    with pytest.raises(KeyError):
        repo.update_and_append("Payroll_Records", "payroll_id", "NOPE", {"gross_salary": 5},
                               {"Audit_Logs": [{"audit_id": "A1"}]})
    with pytest.raises(ValueError):
        repo.update_and_append("Payroll_Records", "payroll_id", "P1", {"gross_salary": 5},
                               {"Audit_Logs": [{"bogus": "x"}]})

    def boom(wb):
        raise OSError("disk")
    monkeypatch.setattr(repo, "_save_atomic", boom)
    with pytest.raises(OSError):
        repo.update_and_append("Payroll_Records", "payroll_id", "P1", {"gross_salary": 5},
                               {"Audit_Logs": [{"audit_id": "A1"}]})
    monkeypatch.undo()
    assert _row(repo, "P1")["gross_salary"] == 1000
    assert repo.read_all("Audit_Logs") == []


def test_update_and_append_respects_immutability_and_lock(repo):
    _add(repo, "P1", "FINALIZED")
    with pytest.raises(ImmutableRecord):
        repo.update_and_append("Payroll_Records", "payroll_id", "P1", {"gross_salary": 5},
                               {"Audit_Logs": [{"audit_id": "A1"}]})
    assert _row(repo, "P1")["gross_salary"] == 1000 and repo.read_all("Audit_Logs") == []
    repo.update_and_append("Payroll_Records", "payroll_id", "P1", {"status": "ADJUSTED"},
                           {"Audit_Logs": [{"audit_id": "A2"}]})
    assert _row(repo, "P1")["status"] == "ADJUSTED"
    repo._lock_path().write_text("x")
    with pytest.raises(Exception, match="open in Excel"):
        repo.update_and_append("Payroll_Records", "payroll_id", "P1", {"status": "ADJUSTED"},
                               {"Audit_Logs": [{"audit_id": "A3"}]})
