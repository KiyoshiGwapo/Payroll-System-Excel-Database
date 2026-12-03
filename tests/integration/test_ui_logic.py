"""UI logic without opening a window. All data is fake."""
from datetime import date
from decimal import Decimal as D

import pytest
from test_workflow_service import A, build

from payroll.domain.models import Attendance
from payroll.domain.period_calc import monthly_period
from payroll.services.access import PermissionDenied, open_session
from payroll.ui.actions import actions_for_status, finalize_confirmation
from payroll.ui.adjustment_view import AdjustmentModel
from payroll.ui.audit_view import AuditModel
from payroll.ui.common import parse_attendance, parse_decimal
from payroll.ui.import_wizard import ImportWizardModel, guess_mapping
from payroll.ui.records_view import delete_allowed, filter_records
from payroll.ui.select_view import available_periods, existing_payroll_warning
from payroll.ui.status_badge import badge_style


def test_each_status_has_distinct_color_icon_and_label():
    styles = [badge_style(s) for s in ("DRAFT", "REVIEWED", "FINALIZED", "ADJUSTED")]
    for attr in ("color", "icon", "label"):
        assert len({getattr(s, attr) for s in styles}) == 4
    assert badge_style("finalized").color == "#16A34A"


def test_no_delete_for_finalized():
    for st in ("REVIEWED", "FINALIZED", "ADJUSTED"):
        assert not delete_allowed(st)
        assert "delete" not in actions_for_status(st)
    assert delete_allowed("DRAFT")


@pytest.mark.parametrize("status,expected", [
    ("DRAFT", ["edit_attendance", "edit_other_items", "recalculate", "mark_reviewed", "delete"]),
    ("REVIEWED", ["view", "return_to_draft", "finalize"]),
    ("FINALIZED", ["view", "print", "export", "add_adjustment"]),
    ("ADJUSTED", ["view", "print", "export", "add_adjustment", "view_adjustments"]),
])
def test_actions_per_status(status, expected):
    assert actions_for_status(status) == expected


def test_actions_narrowed_by_role():
    assert "finalize" not in actions_for_status("REVIEWED", "HR_STAFF")
    assert "finalize" in actions_for_status("REVIEWED", "HR_APPROVER")
    assert "add_adjustment" not in actions_for_status("FINALIZED", "HR_STAFF")
    assert "finalize" not in actions_for_status("REVIEWED", "ADMIN")


def test_finalize_text_matches_design():
    assert finalize_confirmation("E1", "2026-12-A").startswith("Finalize payroll for E1, 2026-12-A?")


def test_filters():
    rows = [{"payroll_id": "1", "employee_id": "EMP-1", "period_id": "2026-12-A", "status": "DRAFT"},
            {"payroll_id": "2", "employee_id": "EMP-2", "period_id": "2026-12-B", "status": "FINALIZED"}]
    assert [r["payroll_id"] for r in filter_records(rows, status="finalized")] == ["2"]
    assert [r["payroll_id"] for r in filter_records(rows, employee="emp-1")] == ["1"]
    assert len(filter_records(rows)) == 2


def test_semi_monthly_offers_two_periods():
    ps = available_periods("SEMI_MONTHLY", 2028, 2)
    assert [p.period_id for p in ps] == ["2028-02-A", "2028-02-B"]
    assert ps[1].end == date(2028, 2, 29)


def test_monthly_offers_one():
    assert [p.period_id for p in available_periods("monthly", 2026, 12)] == ["2026-12-M"]


def test_bad_period_inputs():
    with pytest.raises(ValueError):
        available_periods("WEEKLY", 2026, 1)
    with pytest.raises(ValueError):
        available_periods("MONTHLY", 2026, 13)


def test_existing_payroll_gives_warning():
    recs = [{"employee_id": "E1", "period_id": "2026-12-M", "status": "DRAFT"}]
    p = monthly_period(2026, 12)
    assert "already exists" in existing_payroll_warning("E1", p, recs)
    assert existing_payroll_warning("E2", p, recs) is None


def test_parse_attendance_and_decimal():
    att = parse_attendance({"regular_days": "11", "ot_hours": "1.5"})
    assert att.regular_days == D("11") and att.ot_hours == D("1.5") and att.absences == D(0)
    with pytest.raises(ValueError):
        parse_attendance({"regular_days": "abc"})
    with pytest.raises(ValueError):
        parse_attendance({"regular_days": "-1"})
    with pytest.raises(ValueError):
        parse_decimal("NaN")
    assert parse_decimal("1,250.50") == D("1250.50")


def test_guess_mapping():
    m = guess_mapping(["Employee ID", "Regular Days Worked", "ot_hours", "Junk"])
    assert m == {"employee_id": "Employee ID", "regular_days": "Regular Days Worked",
                 "ot_hours": "ot_hours"}


# ---- wizard, adjustment and audit models against a fake workbook ---------
@pytest.fixture
def repo(tmp_path):
    r = build(tmp_path)
    for i, (n, role) in enumerate([("staff", "HR_STAFF"), ("boss", "HR_APPROVER")], 1):
        r.append("Users", {"user_id": f"U{i}", "username": n, "role": role, "is_active": True})
    return r


def test_confirm_disabled_with_errors(repo, tmp_path):
    from fixtures.make_fixtures import make_import_file
    f = make_import_file(tmp_path / "a.xlsx", [["NOPE", 5, 0, 0]])
    m = ImportWizardModel(open_session(repo, "staff"), A)
    m.choose_file(f)
    assert m.mapping["employee_id"] == "Emp No"
    m.set_mapping({"employee_id": "Emp No", "regular_days": "Days Worked"})
    report = m.validate()
    assert report.errors and not m.confirm_enabled
    with pytest.raises(ValueError):
        m.confirm()


def test_wizard_never_calls_payroll_service(repo, tmp_path, monkeypatch):
    from fixtures.make_fixtures import make_import_file
    from payroll.services import payroll_service

    def boom(*a, **k):
        raise AssertionError("payroll service touched by import")
    for name in ("create_draft", "recalculate", "recompute", "set_other_items"):
        monkeypatch.setattr(payroll_service.PayrollService, name, boom)
    repo2 = repo
    # EMP-0001 already has attendance for A; use a fresh employee in period B-like new id
    from test_workflow_service import emp_row
    repo2.append("Employees", emp_row("EMP-0009"))
    f = make_import_file(tmp_path / "b.xlsx", [["EMP-0009", 11, 2, 0]])
    m = ImportWizardModel(open_session(repo2, "staff"), A)
    m.choose_file(f)
    m.set_mapping({"employee_id": "Emp No", "regular_days": "Days Worked", "ot_hours": "OT Hrs"})
    m.validate()
    assert m.confirm_enabled
    assert m.confirm().startswith("IMP-")
    assert not m.confirm_enabled  # cannot confirm twice


def test_audit_view_denied_for_hr_staff(repo):
    with pytest.raises(PermissionDenied):
        AuditModel(open_session(repo, "staff"))
    rows = AuditModel(open_session(repo, "boss")).rows()
    assert isinstance(rows, list)


def test_adjustment_preview_and_overlap_warning(repo):
    staff, boss = open_session(repo, "staff"), open_session(repo, "boss")
    pid = staff.create_payroll("EMP-0001", A)
    staff.review(pid)
    boss.finalize(pid)
    model = AdjustmentModel(boss, pid)
    p = model.preview("sss_ee", "50")
    assert p["net_pay_impact"] == D("-50.00") and p["after"] == p["before"] + D("50")
    assert p["warning"] is None
    with pytest.raises(ValueError):
        model.preview("sss_ee", "0")
    with pytest.raises(ValueError):
        model.submit("sss_ee", "50", "  ", "d")
    model.submit("sss_ee", "50", "bracket fix", "d")
    assert model.preview("net_pay", "10")["warning"]
    assert len(model.history()) == 1


def test_report_lines_keep_total_row_last(repo):
    from payroll.ui.reports_view import statutory_lines, summary_lines
    staff, boss = open_session(repo, "staff"), open_session(repo, "boss")
    pid = staff.create_payroll("EMP-0001", A)
    staff.review(pid)
    boss.finalize(pid)
    rep = boss.reports()
    lines = statutory_lines(rep.statutory_report(A.period_id))
    assert lines[-1][0] == "TOTAL" and len(lines) == 2
    s = summary_lines(rep.payroll_summary(A.period_id))
    assert s[-1][0] == "TOTAL" and len(s) == 2


def test_sod_permission_error_keeps_its_message():
    from payroll.ui.common import friendly_error
    msg = "Segregation of duties: the user who prepared this payroll cannot finalize it."
    assert friendly_error(PermissionError(msg)) == msg
    assert "Excel" in friendly_error(PermissionError(13, "denied", "C:/secret/x.xlsx"))
    assert "secret" not in friendly_error(PermissionError(13, "denied", "C:/secret/x.xlsx"))
