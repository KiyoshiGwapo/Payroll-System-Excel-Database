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
    got = rows(repo)
    assert len(got) == 2
    assert {r["period_id"] for r in got} == {"2026-12-A", "2026-12-B"}
    assert {r["status"] for r in got} == {"DRAFT"}
    assert {r["payroll_id"] for r in got} == {a, b}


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
    for col, monthly in (("philhealth_ee", "500"), ("philhealth_er", "500"),
                         ("pagibig_ee", "200"), ("pagibig_er", "200"), ("sss_ec", "30")):
        assert sum(D(str(by_id[p][col])) for p in (a, b)) == D(monthly), col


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


def D2(row, col):
    return D(str(row[col]))


def test_cap_binds_when_monthly_due_drops(repo):
    """A is created at the 20000 base; the base then drops to 10000 (SSS and PhilHealth
    monthly due halve; Pag-IBIG is capped and unchanged).
    A+B must never exceed the new due, even when A is recalculated after B exists."""
    svc = PayrollService(repo)
    a = svc.create_draft("EMP-0001", A, "hr1")
    assert D2(rows(repo)[0], "sss_ee") == D("500")
    repo.update("Employees", "employee_id", "EMP-0001", {"monthly_salary": 10000})
    b = svc.create_draft("EMP-0001", B, "hr1")
    cols = ("sss_ee", "sss_er", "philhealth_ee", "philhealth_er", "pagibig_ee", "pagibig_er")
    due = {"sss_ee": 500, "sss_er": 1000, "philhealth_ee": 250, "philhealth_er": 250,
           "pagibig_ee": 200, "pagibig_er": 200}
    by_id = {r["payroll_id"]: r for r in rows(repo)}
    for c in cols:  # A already took more than half; B gets only what is left
        assert D2(by_id[a], c) + D2(by_id[b], c) <= D(due[c]), c
    assert D2(by_id[b], "sss_ee") == D("0")  # A already took the full new due
    svc.recalculate(a, "hr1")  # A excludes itself and sees B's share
    by_id = {r["payroll_id"]: r for r in rows(repo)}
    assert D2(by_id[a], "sss_ee") == D("250")
    for c in cols:
        assert D2(by_id[a], c) + D2(by_id[b], c) <= D(due[c]), c
    svc.recalculate(b, "hr1")  # every cutoff recalculated: month total equals the due exactly
    by_id = {r["payroll_id"]: r for r in rows(repo)}
    for c in cols:
        assert D2(by_id[a], c) + D2(by_id[b], c) == D(due[c]), c


def test_other_month_rows_are_ignored(repo):
    svc = PayrollService(repo)
    nov_a, nov_b = semi_monthly_periods(2026, 11)
    att = AttendanceService(repo)
    for p in (nov_a, nov_b):
        att.save_manual("EMP-0001", p, Attendance(regular_days=D("11")), "hr1")
        svc.create_draft("EMP-0001", p, "hr1")
    dec_a = svc.create_draft("EMP-0001", A, "hr1")
    row = next(r for r in rows(repo) if r["payroll_id"] == dec_a)
    assert D2(row, "sss_ee") == D("500") and D2(row, "philhealth_ee") == D("250")
    assert D2(row, "pagibig_ee") == D("100")


def _setting(repo, value):
    repo.append("Settings", {"key": "statutory_allocation_rule", "value": value})


@pytest.mark.parametrize("rule,first,second", [
    ("SPLIT_EVEN", "500", "500"), ("FIRST_CUTOFF", "1000", "0"),
    ("SECOND_CUTOFF", "0", "1000"),
])
def test_statutory_allocation_rule_setting(repo, rule, first, second):
    _setting(repo, rule)
    svc = PayrollService(repo)
    a = svc.create_draft("EMP-0001", A, "hr1")
    b = svc.create_draft("EMP-0001", B, "hr1")
    by_id = {r["payroll_id"]: r for r in rows(repo)}
    assert D2(by_id[a], "sss_ee") == D(first) and D2(by_id[b], "sss_ee") == D(second)


def test_invalid_allocation_setting_rejected(repo):
    _setting(repo, "HALFSIES")
    with pytest.raises(ValueError, match="statutory_allocation_rule"):
        PayrollService(repo).create_draft("EMP-0001", A, "hr1")
    assert repo.read_all("Payroll_Records") == []


def test_pay_schedule_mismatch_rejected(repo):
    repo.append("Employees", emp_row("EMP-0003", pay_schedule="MONTHLY"))
    AttendanceService(repo).save_manual("EMP-0003", A, Attendance(regular_days=D("11")), "hr1")
    with pytest.raises(ValueError, match="schedule"):
        PayrollService(repo).create_draft("EMP-0003", A, "hr1")
    assert repo.read_all("Payroll_Records") == []


@pytest.mark.parametrize("bad", [1.5, D("NaN"), D("Infinity"), D("-1"), "5"])
def test_other_items_must_be_finite_nonnegative_decimal(repo, bad):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "hr1")
    for args in ((bad, D("0")), (D("0"), bad)):
        with pytest.raises(ValueError) as exc:
            svc.set_other_items(pid, *args, "hr1")
        assert "1.5" not in str(exc.value) and "-1" not in str(exc.value)
    assert len(repo.read_all("Audit_Logs")) == 1


def test_edit_audit_rows(repo):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "hr1")
    svc.set_other_items(pid, D("500.00"), D("100.00"), "hr2")
    svc.recalculate(pid, "hr3")
    audit = repo.read_all("Audit_Logs")
    assert len(audit) == 3 and len({r["audit_id"] for r in audit}) == 3
    for row, user in zip(audit[1:], ("hr2", "hr3")):
        assert row["action"] == "EDIT" and row["entity_id"] == pid and row["user_id"] == user
        assert row["previous_status"] == "DRAFT" and row["new_status"] == "DRAFT"
        assert "500" not in row["details"] and "100" not in row["details"]
    assert "other_earnings" in audit[1]["details"]


def test_recalculate_audit_includes_warnings(repo):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "hr1")
    svc.set_other_items(pid, D("0"), D("999999"), "hr1")
    assert "NEGATIVE_NET" in repo.read_all("Audit_Logs")[-1]["details"]
    svc.recalculate(pid, "hr1")
    assert "NEGATIVE_NET" in repo.read_all("Audit_Logs")[-1]["details"]


def test_blank_setting_defaults_to_split_even(repo):
    _setting(repo, "  ")
    svc = PayrollService(repo)
    a = svc.create_draft("EMP-0001", A, "hr1")
    assert D2(next(r for r in rows(repo) if r["payroll_id"] == a), "sss_ee") == D("500")


def test_setting_is_actually_read_and_case_insensitive(repo, monkeypatch):
    _setting(repo, "split_even")
    seen = []
    original = repo.read_all
    monkeypatch.setattr(repo, "read_all", lambda sheet: (seen.append(sheet), original(sheet))[1])
    PayrollService(repo).create_draft("EMP-0001", A, "hr1")
    assert "Settings" in seen


def test_edit_and_audit_saved_together(repo, monkeypatch):
    svc = PayrollService(repo)
    pid = svc.create_draft("EMP-0001", A, "hr1")
    calls = []
    original = repo._save_atomic
    monkeypatch.setattr(repo, "_save_atomic", lambda wb: (calls.append(1), original(wb))[1])
    svc.set_other_items(pid, D("5"), D("0"), "hr1")
    assert len(calls) == 1
    assert len(repo.read_all("Audit_Logs")) == 2
