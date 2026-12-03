"""Full HR flow through the secured services, plus seed scripts. Fake data only."""
from datetime import date
from decimal import Decimal as D

import pytest
from fixtures.make_fixtures import make_import_file

from payroll.domain.models import Attendance
from payroll.domain.period_calc import semi_monthly_periods
from payroll.domain.tables import row_is_verified
from payroll.repository.excel_repository import ExcelRepository
from payroll.services.access import open_session
from payroll.services.workflow_service import RequiredConfigUnverified
from scripts import seed_config as sc
from scripts import seed_demo as sd

A, B = semi_monthly_periods(2026, 12)


@pytest.fixture
def demo(tmp_path):
    return sd.build_demo(tmp_path / "demo.xlsx", tmp_path / "bk")


def test_seed_tables_are_flagged_unverified(tmp_path):
    from payroll.repository.schema import create_workbook
    path = tmp_path / "x.xlsx"
    create_workbook(path)
    repo = ExcelRepository(path, tmp_path / "bk")
    added = sc.seed_config(repo)
    assert all(added[s] > 0 for s in ("SSS_Table", "PhilHealth_Table", "PagIBIG_Table",
                                      "Tax_Table", "Salary_Rules"))
    for sheet in ("SSS_Table", "PhilHealth_Table", "PagIBIG_Table", "Tax_Table", "Salary_Rules"):
        rows = repo.read_all(sheet)
        assert rows and not any(row_is_verified(r) for r in rows)


def test_seed_config_never_overwrites_existing(tmp_path):
    from payroll.repository.schema import create_workbook
    path = tmp_path / "x.xlsx"
    create_workbook(path)
    repo = ExcelRepository(path, tmp_path / "bk")
    sc.seed_config(repo)
    again = sc.seed_config(repo)
    assert set(again.values()) == {0}


def test_demo_only_in_temporary_files():
    for bad in ("../evil.xlsx", "sub/x.xlsx", "C:/x.xlsx", "notes.txt"):
        with pytest.raises(ValueError):
            sd.safe_target(bad)
    assert sd.safe_target("demo.xlsx").parent.name == "Temporary Files"


def test_unverified_seed_blocks_finalize(tmp_path):
    from payroll.repository.schema import create_workbook
    path = tmp_path / "x.xlsx"
    create_workbook(path)
    repo = ExcelRepository(path, tmp_path / "bk")
    sc.seed_config(repo)
    sd_rows = sd.EMPLOYEES[0]
    repo.append("Employees", {**sd_rows, "sss_enabled": True, "philhealth_enabled": True,
                              "pagibig_enabled": True, "tax_enabled": True, "is_active": True})
    for n, (u, f, r) in enumerate(sd.USERS, 1):
        repo.append("Users", {"user_id": f"USR-{n:04d}", "username": u, "role": r, "is_active": True})
    staff, boss = open_session(repo, "staff"), open_session(repo, "boss")
    staff.save_attendance("EMP-0001", A, Attendance(regular_days=D("11")))
    pid = staff.create_payroll("EMP-0001", A)
    staff.review(pid)
    with pytest.raises(RequiredConfigUnverified):
        boss.finalize(pid)


def test_full_hr_flow_monthly_employee_semi_monthly(demo):
    staff, boss = open_session(demo, "staff"), open_session(demo, "boss")
    for p in (A, B):
        staff.save_attendance("EMP-0001", p, Attendance(regular_days=D("11"), ot_hours=D("2")))
    pa = staff.create_payroll("EMP-0001", A)
    pb = staff.create_payroll("EMP-0001", B)
    staff.set_other_items(pa, D("500"), D("0"))
    staff.recalculate(pa)
    staff.review(pa)
    staff.review(pb)
    boss.finalize(pa)
    boss.finalize(pb)
    net_a = next(r for r in demo.read_all("Payroll_Records") if r["payroll_id"] == pa)["net_pay"]
    rep = boss.reports()
    before = rep.payroll_summary(A.period_id)
    assert before.grand_total == D(str(net_a))
    boss.add_adjustment(pa, "other_earnings", D("100"), "bonus fix", "late bonus")
    after = rep.payroll_summary(A.period_id)
    assert after.original_total == before.original_total
    assert after.adjustment_total == D("100.00")
    assert after.grand_total == before.grand_total + D("100.00")  # counted once, not twice
    assert [r.status for r in after.rows] == ["ADJUSTED"]
    pdf = boss.render_payslip(pa, demo.path.parent)
    assert pdf.exists() and pdf.suffix == ".pdf"


def test_full_hr_flow_daily_employee_with_import(demo, tmp_path):
    staff, boss = open_session(demo, "staff"), open_session(demo, "boss")
    f = make_import_file(tmp_path / "att.xlsx", [["EMP-0002", 11, 3, 10]])
    mapping = {"employee_id": "Emp No", "regular_days": "Days Worked",
               "ot_hours": "OT Hrs", "late_minutes": "Late Min"}
    report = staff.import_validate(f, mapping, B)
    assert not report.errors
    before_rows = len(demo.read_all("Payroll_Records"))
    staff.import_confirm(report)
    assert len(demo.read_all("Payroll_Records")) == before_rows  # import never calculates
    pid = staff.create_payroll("EMP-0002", B)
    staff.review(pid)
    boss.finalize(pid)
    row = next(r for r in demo.read_all("Payroll_Records") if r["payroll_id"] == pid)
    assert row["status"] == "FINALIZED" and row["finalized_by"] == "boss"
    boss.add_adjustment(pid, "net_pay", D("-50"), "overpaid", "correct")
    stat = boss.reports().statutory_report("2026-12")
    assert stat[-1]["employee_id"] == "TOTAL" and len(stat) == 2
    hist = boss.reports().employee_history("EMP-0002")
    assert len(hist) == 1 and len(hist[0].adjustments) == 1
