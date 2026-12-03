"""Payslip PDF. All data is fake. PDFs are written only under tmp_path."""
from decimal import Decimal as D

import pytest
from test_workflow_service import A, build

from payroll.services.adjustment_service import AdjustmentService
from payroll.services.payroll_service import PayrollService
from payroll.services.payslip_service import PayslipService
from payroll.services.workflow_service import WorkflowService

FULL = {"tin": "123-456-789-001", "sss_no": "34-5678901-2",
        "philhealth_no": "12-345678901-2", "pagibig_no": "1234-5678-9012"}


@pytest.fixture
def repo(tmp_path):
    r = build(tmp_path)
    # give the fake employee government IDs (test-only direct sheet edit via repository)
    r.update("Employees", "employee_id", "EMP-0001", dict(FULL))
    return r


def draft(repo):
    return PayrollService(repo).create_draft("EMP-0001", A, "prep")


def reviewed(repo):
    p = draft(repo)
    WorkflowService(repo).review(p, "rev")
    return p


def finalized(repo):
    p = reviewed(repo)
    WorkflowService(repo).finalize(p, "fin")
    return p


def render(repo, tmp_path, pid):
    out = PayslipService(repo).render_payslip(pid, tmp_path / "exports")
    return out, out.read_bytes()


def test_pdf_created_in_exports(repo, tmp_path):
    p = draft(repo)
    out, data = render(repo, tmp_path, p)
    assert out.parent == tmp_path / "exports" and out.name == f"payslip_{p}.pdf"
    assert data.startswith(b"%PDF")
    # same payroll again overwrites the same file
    assert PayslipService(repo).render_payslip(p, tmp_path / "exports") == out


def test_not_final_watermark_for_draft(repo, tmp_path):
    assert b"NOT FINAL" in render(repo, tmp_path, draft(repo))[1]


def test_not_final_watermark_for_reviewed(repo, tmp_path):
    assert b"NOT FINAL" in render(repo, tmp_path, reviewed(repo))[1]


def test_finalized_has_no_watermark(repo, tmp_path):
    assert b"NOT FINAL" not in render(repo, tmp_path, finalized(repo))[1]


def _info(data: bytes) -> bytes:
    start = data.index(b"/Author") if b"/Author" in data else data.index(b"/Title")
    start = min(start, data.index(b"/Title"))
    return data[max(0, start - 200):data.index(b">>", start) + 2]


def test_ids_masked(repo, tmp_path):
    from payroll.services.payslip_service import mask_id
    data = render(repo, tmp_path, draft(repo))[1]
    for full in FULL.values():
        assert full.encode() not in data
        assert full.replace("-", "").encode() not in data
        assert mask_id(full).encode() in data
        assert mask_id(full)[-4:] == full.replace("-", "")[-4:]
    info = _info(data)
    for full in FULL.values():
        assert full.encode() not in info and full.replace("-", "").encode() not in info
    for name in (b"Fake", b"Test", b"EMP-0001"):
        assert name not in info
    for key in (b"/Title", b"/Author", b"/Subject", b"/Creator", b"/Producer"):
        assert key in data


def test_mask_id_last_four_alphanumeric():
    from payroll.services.payslip_service import mask_id
    assert mask_id("12-345678901-2") == "***-**-9012"
    assert mask_id("1234 5678 9012-") == "***-**-9012"
    assert mask_id("12") == "***" and mask_id(None) == ""


@pytest.mark.parametrize("stored", ["", "PENDING", "  draft "])
def test_watermark_fails_closed_on_unknown_status(repo, tmp_path, stored):
    p = draft(repo)
    repo.update("Payroll_Records", "payroll_id", p, {"status": stored})
    assert render(repo, tmp_path, p)[1].count(b"NOT FINAL") == 1


def test_watermark_once_per_page_and_long_text_fits(repo, tmp_path):
    import re
    p = draft(repo)
    repo.append("Settings", {"key": "company_name", "value": "Long Co " * 60})
    repo.update("Employees", "employee_id", "EMP-0001", {"position": "P" * 300})
    data = render(repo, tmp_path, p)[1]
    assert data.count(b"NOT FINAL") == len(re.findall(rb"/Type /Page(?!s)", data))
    assert b"P" * 300 not in data and b"Long Co " * 60 not in data


def test_continuation_pages_have_header_and_no_watermark(repo, tmp_path):
    import re
    p = finalized(repo)
    for i in range(40):
        AdjustmentService(repo).add_adjustment(p, "basic_salary", D("1.00"),
                                               f"Reason number {i}", "d", "adj")
    data = render(repo, tmp_path, p)[1]
    pages = len(re.findall(rb"/Type /Page(?!s)", data))
    assert pages >= 2
    assert b"NOT FINAL" not in data
    assert data.count(b"PAYSLIP") >= pages  # compact header repeated on each page
    assert b"Reason number 39" in data


def test_company_fallback_logs_warning(repo, tmp_path, caplog):
    import logging
    with caplog.at_level(logging.WARNING):
        render(repo, tmp_path, draft(repo))
    assert any("company_name" in r.getMessage() for r in caplog.records)


def test_deduction_adjustment_lowers_net(repo, tmp_path):
    p = finalized(repo)
    orig = D(str(next(r for r in repo.read_all("Payroll_Records")
                      if r["payroll_id"] == p)["net_pay"]))
    AdjustmentService(repo).add_adjustment(p, "sss_ee", D("30.00"), "Late SSS fix", "d", "adj")
    data = render(repo, tmp_path, p)[1]
    assert b"-30.00" in data  # impact
    assert f"{orig - D('30.00'):,.2f}".encode() in data  # adjusted net lowered by 30


def test_adjusted_lists_adjustments_and_totals(repo, tmp_path):
    p = finalized(repo)
    orig = D(str(next(r for r in repo.read_all("Payroll_Records")
                      if r["payroll_id"] == p)["net_pay"]))
    AdjustmentService(repo).add_adjustment(p, "basic_salary", D("1500.50"),
                                           "Missed shift correction", "d", "adj")
    AdjustmentService(repo).add_adjustment(p, "total_earnings", D("999.00"),
                                           "Derived subtotal note", "d", "adj")
    out, data = render(repo, tmp_path, p)
    assert b"NOT FINAL" not in data
    assert b"Missed shift correction" in data and b"Derived subtotal note" in data
    assert b"basic_salary" in data or b"Basic Salary" in data
    assert f"{orig:,.2f}".encode() in data
    assert b"1,500.50" in data
    assert f"{orig + D('1500.50'):,.2f}".encode() in data  # adjusted net, derived ignored


def test_money_two_dp_thousands(repo, tmp_path):
    p = finalized(repo)
    row = next(r for r in repo.read_all("Payroll_Records") if r["payroll_id"] == p)
    data = render(repo, tmp_path, p)[1]
    assert f"{D(str(row['gross_salary'])):,.2f}".encode() in data
    assert b"10,000.00" in data  # basic salary half of 20,000


def test_unknown_payroll_clear_error(repo, tmp_path):
    with pytest.raises(KeyError) as e:
        PayslipService(repo).render_payslip("PAY-NOPE-9999", tmp_path / "exports")
    assert "NOPE" not in str(e.value)
    assert not (tmp_path / "exports").exists() or not list((tmp_path / "exports").iterdir())


def test_workbook_not_modified(repo, tmp_path):
    import hashlib
    path = tmp_path / "payroll.xlsx"
    p = finalized(repo)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    render(repo, tmp_path, p)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
