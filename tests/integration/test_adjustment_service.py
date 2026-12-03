"""Adjustments to finalized payroll. All data is fake."""
from decimal import Decimal as D

import pytest
from test_workflow_service import A, build

from payroll.repository.excel_repository import ExcelRepository, StaleWrite
from payroll.services.adjustment_service import (
    ADJUSTABLE_FIELDS, DERIVED_FIELDS, AdjustmentService, NotAdjustable,
)
from payroll.services.payroll_service import _RESULT_COLUMNS, PayrollService
from payroll.services.workflow_service import WorkflowService


@pytest.fixture
def repo(tmp_path):
    return build(tmp_path)


@pytest.fixture
def pid(repo):
    p = PayrollService(repo).create_draft("EMP-0001", A, "prep")
    wf = WorkflowService(repo)
    wf.review(p, "rev")
    wf.finalize(p, "fin")
    return p


def prow(repo, pid):
    return next(r for r in repo.read_all("Payroll_Records") if r["payroll_id"] == pid)


def test_every_adjustable_column_is_classified():
    assert set(ADJUSTABLE_FIELDS) == set(_RESULT_COLUMNS)
    assert set(ADJUSTABLE_FIELDS.values()) <= {1, -1, 0}


def test_adjustment_requires_reason_and_description(repo, pid):
    svc = AdjustmentService(repo)
    for reason, desc in (("", "d"), ("  ", "d"), ("r", ""), ("r", None), (None, "d")):
        with pytest.raises(ValueError):
            svc.add_adjustment(pid, "basic_salary", D("10.00"), reason, desc, "adj")
    with pytest.raises(ValueError):
        svc.add_adjustment(pid, "basic_salary", D("10.00"), "r", "d", " ")
    assert repo.read_all("Payroll_Adjustments") == []
    assert prow(repo, pid)["status"] == "FINALIZED"


@pytest.mark.parametrize("amount", [D("0"), D("0.00"), D("1.005"), D("NaN"), D("Infinity"),
                                    1.5, "5.00", True])
def test_bad_amounts_rejected(repo, pid, amount):
    with pytest.raises(ValueError):
        AdjustmentService(repo).add_adjustment(pid, "basic_salary", amount, "r", "d", "adj")
    assert repo.read_all("Payroll_Adjustments") == []


@pytest.mark.parametrize("field", ["status", "payroll_id", "created_at", "nope", ""])
def test_unknown_or_non_money_field_rejected(repo, pid, field):
    with pytest.raises(ValueError):
        AdjustmentService(repo).add_adjustment(pid, field, D("1.00"), "r", "d", "adj")
    assert repo.read_all("Payroll_Adjustments") == []


def test_only_finalized_or_adjusted_can_be_adjusted(repo):
    p = PayrollService(repo).create_draft("EMP-0001", A, "prep")
    svc = AdjustmentService(repo)
    with pytest.raises(NotAdjustable):
        svc.add_adjustment(p, "basic_salary", D("1.00"), "r", "d", "adj")
    WorkflowService(repo).review(p, "rev")
    with pytest.raises(NotAdjustable):
        svc.add_adjustment(p, "basic_salary", D("1.00"), "r", "d", "adj")
    assert repo.read_all("Payroll_Adjustments") == []
    assert p not in str(NotAdjustable("x"))
    assert len(repo.read_all("Audit_Logs")) == 2  # create + review only


def test_missing_payroll(repo):
    with pytest.raises(KeyError):
        AdjustmentService(repo).add_adjustment("PAY-X", "basic_salary", D("1.00"), "r", "d", "a")


def test_original_row_values_unchanged(repo, pid):
    before = prow(repo, pid)
    AdjustmentService(repo).add_adjustment(pid, "basic_salary", D("100.00"), "r", "d", "adj")
    after = prow(repo, pid)
    for k in before:
        if k != "status":
            assert after[k] == before[k]


def test_status_becomes_adjusted_and_audit_logged(repo, pid):
    aid = AdjustmentService(repo).add_adjustment(
        pid, "basic_salary", D("100.00"), "typo", "fix pay", "adj")
    assert prow(repo, pid)["status"] == "ADJUSTED"
    adj = repo.read_all("Payroll_Adjustments")
    assert len(adj) == 1 and adj[0]["adjustment_id"] == aid
    assert adj[0]["adjusted_by"] == "adj" and adj[0]["adjusted_at"]
    assert adj[0]["employee_id"] == "EMP-0001" and adj[0]["period_id"] == prow(repo, pid)["period_id"]
    last = repo.read_all("Audit_Logs")[-1]
    assert last["action"] == "ADJUSTMENT" and last["entity_id"] == pid
    assert last["previous_status"] == "FINALIZED" and last["new_status"] == "ADJUSTED"
    assert last["user_id"] == "adj" and aid in last["details"]


def test_multiple_adjustments_accumulate(repo, pid):
    svc = AdjustmentService(repo)
    orig = D(str(prow(repo, pid)["basic_salary"]))
    a1 = svc.add_adjustment(pid, "basic_salary", D("100.00"), "r", "d", "adj")
    a2 = svc.add_adjustment(pid, "basic_salary", D("-30.50"), "r", "d", "adj")
    assert a1 != a2
    rows = svc.list_adjustments(pid)
    assert [r["adjustment_id"] for r in rows] == [a1, a2]
    assert D(str(rows[0]["previous_value"])) == orig
    assert D(str(rows[0]["new_value"])) == orig + D("100.00")
    assert D(str(rows[1]["previous_value"])) == orig + D("100.00")
    assert D(str(rows[1]["new_value"])) == orig + D("69.50")
    assert svc.effective_value(pid, "basic_salary") == orig + D("69.50")
    assert prow(repo, pid)["status"] == "ADJUSTED"
    assert repo.read_all("Audit_Logs")[-1]["previous_status"] == "ADJUSTED"
    # other fields untouched
    assert svc.effective_value(pid, "ot_pay") == D(str(prow(repo, pid)["ot_pay"])).quantize(D("0.01"))


def test_net_pay_impact_for_deduction_field_is_negated(repo, pid):
    svc = AdjustmentService(repo)
    svc.add_adjustment(pid, "sss_ee", D("50.00"), "r", "d", "adj")
    svc.add_adjustment(pid, "basic_salary", D("20.00"), "r", "d", "adj")
    svc.add_adjustment(pid, "sss_er", D("5.00"), "r", "d", "adj")
    svc.add_adjustment(pid, "net_pay", D("-7.00"), "r", "d", "adj")
    impacts = [D(str(r["net_pay_impact"])) for r in svc.list_adjustments(pid)]
    assert impacts == [D("-50.00"), D("20.00"), D("0.00"), D("-7.00")]


def test_status_changed_between_read_and_save_raises_stale_and_writes_nothing(
        repo, pid, monkeypatch):
    real = PayrollService._payroll_row

    def racing(self, payroll_id):
        r = real(self, payroll_id)
        if r["status"] == "FINALIZED":  # another writer moves it on after our read
            repo.update_and_append("Payroll_Records", "payroll_id", payroll_id,
                                   {"status": "ADJUSTED"}, {})
        return r
    monkeypatch.setattr(PayrollService, "_payroll_row", racing)
    audits = len(repo.read_all("Audit_Logs"))
    with pytest.raises(StaleWrite):
        AdjustmentService(repo).add_adjustment(pid, "basic_salary", D("1.00"), "r", "d", "adj")
    assert repo.read_all("Payroll_Adjustments") == []
    assert len(repo.read_all("Audit_Logs")) == audits


def test_derived_fields_are_adjustable_columns():
    assert set(DERIVED_FIELDS) <= set(ADJUSTABLE_FIELDS)


def test_absurd_amounts_rejected_and_cap_boundary(repo, pid):
    svc = AdjustmentService(repo)
    for bad in (D("1E+30"), D("-1E+30"), D("100000000.00"), D("1E+400")):
        with pytest.raises(ValueError) as e:
            svc.add_adjustment(pid, "basic_salary", bad, "r", "d", "adj")
        assert "E+" not in str(e.value)
    assert repo.read_all("Payroll_Adjustments") == []
    svc.add_adjustment(pid, "basic_salary", D("99999999.99"), "r", "d", "adj")
    assert len(repo.read_all("Payroll_Adjustments")) == 1


def test_list_other_payroll_empty_and_unknown_effective(repo, pid):
    svc = AdjustmentService(repo)
    assert svc.list_adjustments(pid) == []
    with pytest.raises(ValueError):
        svc.effective_value(pid, "status")
    with pytest.raises(KeyError):
        svc.effective_value("PAY-NOPE", "basic_salary")
