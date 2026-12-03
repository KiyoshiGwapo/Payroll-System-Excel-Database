"""Read-only reports. All data is fake."""
import hashlib
from decimal import Decimal as D

import pytest
from test_workflow_service import A, B, build, emp_row

from payroll.domain.models import Attendance
from payroll.services.adjustment_service import AdjustmentService
from payroll.services.attendance_service import AttendanceService
from payroll.services.payroll_service import PayrollService
from payroll.services.report_service import OVERLAP, ReportService
from payroll.services.workflow_service import WorkflowService


@pytest.fixture
def repo(tmp_path):
    return build(tmp_path)


def finalize(repo, eid, period):
    p = PayrollService(repo).create_draft(eid, period, "prep")
    wf = WorkflowService(repo)
    wf.review(p, "rev")
    wf.finalize(p, "fin")
    return p


def prow(repo, pid):
    return next(r for r in repo.read_all("Payroll_Records") if r["payroll_id"] == pid)


def adj(repo, pid, field, amount):
    AdjustmentService(repo).add_adjustment(pid, field, D(amount), "r", "d", "adj")


def test_total_equals_original_plus_adjustments_not_twice(repo):
    p = finalize(repo, "EMP-0001", A)
    orig = D(str(prow(repo, p)["net_pay"]))
    adj(repo, p, "basic_salary", "100.00")   # +100
    adj(repo, p, "sss_ee", "30.00")          # -30
    adj(repo, p, "sss_er", "9.00")           # 0
    adj(repo, p, "total_earnings", "500.00") # derived: never counted
    s = ReportService(repo).payroll_summary(A.period_id)
    assert s.original_total == orig
    assert s.adjustment_total == D("70.00")
    assert s.grand_total == orig + D("70.00")
    [row] = s.rows
    assert (row.original_net_pay, row.adjustment_total, row.effective_net_pay) == (
        orig, D("70.00"), orig + D("70.00"))
    assert row.status == "ADJUSTED" and row.warnings == [] and s.warnings == []


def test_draft_excluded(repo):
    f = finalize(repo, "EMP-0001", A)
    repo.append("Employees", emp_row("EMP-0002"))
    AttendanceService(repo).save_manual("EMP-0002", A, Attendance(regular_days=D("11")), "hr1")
    PayrollService(repo).create_draft("EMP-0002", A, "prep")        # DRAFT
    AttendanceService(repo).save_manual("EMP-0002", B, Attendance(regular_days=D("11")), "hr1")
    rev = PayrollService(repo).create_draft("EMP-0002", B, "prep")  # REVIEWED, other period
    WorkflowService(repo).review(rev, "rev")
    s = ReportService(repo).payroll_summary(A.period_id)
    assert [r.payroll_id for r in s.rows] == [f]
    assert s.original_total == D(str(prow(repo, f)["net_pay"]))
    assert ReportService(repo).payroll_summary(B.period_id).rows == []
    assert ReportService(repo).employee_history("EMP-0002") == []
    assert all(r["employee_id"] == "EMP-0001" for r in ReportService(repo).statutory_report(A.period_id)[:-1])


def test_employer_and_employee_shares_separate(repo):
    p = finalize(repo, "EMP-0001", A)
    row = prow(repo, p)
    adj(repo, p, "sss_er", "4.00")
    adj(repo, p, "sss_ee", "-2.00")
    lines = ReportService(repo).statutory_report(A.period_id)
    emp, total = lines
    assert emp["employee_id"] == "EMP-0001" and total["employee_id"] == "TOTAL"
    assert emp["sss_er"] == D(str(row["sss_er"])) + D("4.00")
    assert emp["sss_ee"] == D(str(row["sss_ee"])) - D("2.00")
    assert emp["sss_ec"] == D(str(row["sss_ec"]))
    assert emp["philhealth_er"] == D(str(row["philhealth_er"]))
    assert emp["withholding_tax"] == D(str(row["withholding_tax"]))
    assert total["sss_er"] == emp["sss_er"] and total["sss_ee"] == emp["sss_ee"]
    # employer adjustment never reaches net
    s = ReportService(repo).payroll_summary(A.period_id)
    assert s.adjustment_total == D("2.00")  # only sss_ee -(-2.00)


def test_history_nests_adjustments(repo):
    pb = finalize(repo, "EMP-0001", B)
    pa = finalize(repo, "EMP-0001", A)
    adj(repo, pa, "basic_salary", "10.00")
    adj(repo, pa, "ot_pay", "5.00")
    h = ReportService(repo).employee_history("EMP-0001")
    assert [x.payroll_id for x in h] == [pa, pb]  # oldest period first
    assert [x.period_id for x in h] == [A.period_id, B.period_id]
    assert [a["field_name"] for a in h[0].adjustments] == ["basic_salary", "ot_pay"]
    assert h[1].adjustments == [] and h[1].status == "FINALIZED"
    assert h[0].status == "ADJUSTED" and h[0].original["net_pay"] == prow(repo, pa)["net_pay"]
    assert ReportService(repo).employee_history("EMP-9999") == []


def test_adjustment_overlap_warning(repo):
    p = finalize(repo, "EMP-0001", A)
    orig = D(str(prow(repo, p)["net_pay"]))
    adj(repo, p, "net_pay", "-25.00")
    adj(repo, p, "basic_salary", "100.00")
    s = ReportService(repo).payroll_summary(A.period_id)
    assert s.adjustment_total == D("-25.00")  # net_pay adjustments only
    assert s.grand_total == orig - D("25.00")
    assert s.rows[0].warnings == [OVERLAP] and s.warnings == [OVERLAP]


def test_derived_field_adjustment_not_counted(repo):
    p = finalize(repo, "EMP-0001", A)
    for f in ("total_earnings", "gross_salary", "total_deductions"):
        adj(repo, p, f, "50.00")
    s = ReportService(repo).payroll_summary(A.period_id)
    assert s.adjustment_total == D("0.00") and s.rows[0].warnings == []
    assert s.grand_total == s.original_total
    assert len(ReportService(repo).employee_history("EMP-0001")[0].adjustments) == 3


def test_month_spanning_two_cutoff_statutory_report(repo):
    pa = finalize(repo, "EMP-0001", A)
    pb = finalize(repo, "EMP-0001", B)
    ra, rb = prow(repo, pa), prow(repo, pb)
    adj(repo, pb, "pagibig_ee", "1.00")
    svc = ReportService(repo)
    month = svc.statutory_report(A.period_id[:7])
    one = svc.statutory_report(A.period_id)
    for f in ("sss_ee", "sss_er", "philhealth_ee", "withholding_tax"):
        assert month[0][f] == D(str(ra[f])) + D(str(rb[f]))
    assert month[0]["pagibig_ee"] == D(str(ra["pagibig_ee"])) + D(str(rb["pagibig_ee"])) + D("1.00")
    assert one[0]["sss_ee"] == D(str(ra["sss_ee"]))
    assert month[-1]["sss_ee"] == month[0]["sss_ee"]
    assert svc.statutory_report("2027-01") == [
        {"employee_id": "TOTAL", **{k: D("0.00") for k in month[-1] if k != "employee_id"}}]


@pytest.mark.parametrize("bad", ["", "2026", "2026-13", "2026-12-C", "2026-12-A ", None, 202612,
                                 "PAY-000001", "2026-1"])
def test_statutory_report_rejects_bad_input(repo, bad):
    with pytest.raises(ValueError) as e:
        ReportService(repo).statutory_report(bad)
    assert "PAY-" not in str(e.value)


def test_unknown_period_returns_empty_summary(repo):
    finalize(repo, "EMP-0001", A)
    s = ReportService(repo).payroll_summary("2030-01-A")
    assert s.rows == [] and s.warnings == []
    assert s.original_total == s.adjustment_total == s.grand_total == D("0.00")


def test_reports_do_not_mutate_workbook(repo):
    p = finalize(repo, "EMP-0001", A)
    adj(repo, p, "basic_salary", "10.00")
    digest = lambda: hashlib.sha256(repo.path.read_bytes()).hexdigest()
    before = digest()
    svc = ReportService(repo)
    svc.payroll_summary(A.period_id)
    svc.employee_history("EMP-0001")
    svc.statutory_report(A.period_id)
    svc.statutory_report(A.period_id[:7])
    assert digest() == before
