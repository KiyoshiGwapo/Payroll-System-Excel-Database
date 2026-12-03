import hashlib
from decimal import Decimal as D

import pytest
from fixtures.make_fixtures import HEADERS, MAPPING, make_import_file

from payroll.domain.period_calc import semi_monthly_periods
from payroll.repository.excel_repository import ExcelRepository
from payroll.repository.schema import create_workbook
from payroll.services.import_service import confirm, preview, validate

PERIOD = semi_monthly_periods(2026, 12)[0]
LEN = (PERIOD.end - PERIOD.start).days + 1


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "payroll.xlsx"
    create_workbook(path)
    r = ExcelRepository(path, tmp_path / "backups")
    for n in (1, 2, 3):
        r.append("Employees", {"employee_id": f"EMP-000{n}", "last_name": "Fake", "is_active": "Y"})
    return r


def _file(tmp_path, rows, name="in.xlsx"):
    return make_import_file(tmp_path / name, rows)


def test_preview_headers_and_limit(tmp_path):
    f = _file(tmp_path, [[f"EMP-000{i}", 10, 0, 0] for i in (1, 2, 3)])
    p = preview(f, max_rows=2)
    assert p.headers == HEADERS and len(p.rows) == 2


def test_unknown_employee_flagged(tmp_path, repo):
    f = _file(tmp_path, [["EMP-0001", 10, 1, 0], ["EMP-9999", 10, 1, 0]])
    rep = validate(f, MAPPING, PERIOD, repo)
    assert rep.rows_ok == 1
    assert [(e.row, e.employee_id, e.field) for e in rep.errors] == [(3, "***9999", "employee_id")]
    assert "unknown" in rep.errors[0].problem.lower()


def test_duplicate_employee_in_file_flagged(tmp_path, repo):
    f = _file(tmp_path, [["EMP-0001", 10, 0, 0], ["EMP-0002", 9, 0, 0], ["EMP-0001", 8, 0, 0]])
    rep = validate(f, MAPPING, PERIOD, repo)
    assert rep.rows_ok == 2
    assert [(e.row, e.employee_id) for e in rep.errors] == [(4, "EMP-0001")]
    assert "duplicate" in rep.errors[0].problem.lower()


def test_existing_attendance_for_period_flagged(tmp_path, repo):
    repo.append("Attendance_Records", {"attendance_id": "ATT-000001", "employee_id": "EMP-0001",
                                       "period_id": PERIOD.period_id, "source": "MANUAL"})
    f = _file(tmp_path, [["EMP-0001", 10, 0, 0], ["EMP-0002", 10, 0, 0]])
    rep = validate(f, MAPPING, PERIOD, repo)
    assert rep.rows_ok == 1
    assert [(e.row, e.employee_id) for e in rep.errors] == [(2, "EMP-0001")]
    assert "already" in rep.errors[0].problem.lower()


@pytest.mark.parametrize("status", ["FINALIZED", "ADJUSTED"])
def test_finalized_period_rows_rejected(tmp_path, repo, status):
    repo.append("Payroll_Records", {"payroll_id": "P1", "employee_id": "EMP-0001",
                                    "period_id": PERIOD.period_id, "status": status,
                                    "net_pay": 98765, "basic_salary": 54321})
    f = _file(tmp_path, [["EMP-0001", 10, 0, 0], ["EMP-0002", 10, 0, 0]])
    rep = validate(f, MAPPING, PERIOD, repo)
    assert rep.rows_ok == 1
    assert [(e.row, e.employee_id) for e in rep.errors] == [(2, "EMP-0001")]
    text = rep.errors[0].problem
    assert "finalized" in text.lower() and "98765" not in text and "54321" not in text


def test_invalid_values_flagged(tmp_path, repo):
    f = _file(tmp_path, [
        ["EMP-0001", "ten", 0, 0],     # text in numeric cell
        ["EMP-0002", 10, -1, 0],       # negative
        ["EMP-0003", 10, 24.5, 0],     # hours over 24
    ])
    rep = validate(f, MAPPING, PERIOD, repo)
    assert rep.rows_ok == 0
    got = [(e.row, e.employee_id, e.field) for e in rep.errors]
    assert got == [(2, "EMP-0001", "regular_days"), (3, "EMP-0002", "ot_hours"),
                   (4, "EMP-0003", "ot_hours")]
    assert "ten" not in rep.errors[0].problem
    assert all(e.problem for e in rep.errors)


def test_blank_rows_skipped(tmp_path, repo):
    f = _file(tmp_path, [["EMP-0001", 10, 0, 0], [None, None, None, None], ["", None, "", None],
                         ["EMP-0002", 9, 0, 0]])
    rep = validate(f, MAPPING, PERIOD, repo)
    assert rep.rows_ok == 2 and rep.errors == []


def test_confirm_blocked_with_errors(tmp_path, repo):
    f = _file(tmp_path, [["EMP-0001", 10, 0, 0], ["EMP-9999", 10, 0, 0]])
    rep = validate(f, MAPPING, PERIOD, repo)
    with pytest.raises(ValueError):
        confirm(rep, "hr1")
    assert repo.read_all("Attendance_Records") == []
    assert repo.read_all("Attendance_Import_Logs") == []


def test_confirm_writes_log_with_hash(tmp_path, repo):
    f = _file(tmp_path, [["EMP-0001", 11, "2.5", 15], ["EMP-0002", 9, 0, 0]])
    rep = validate(f, MAPPING, PERIOD, repo)
    assert rep.errors == []
    iid = confirm(rep, "hr1")
    assert iid == "IMP-000001"
    rows = repo.read_all("Attendance_Records")
    assert [r["attendance_id"] for r in rows] == ["ATT-000001", "ATT-000002"]
    r1 = rows[0]
    assert (r1["source"], r1["status"], r1["import_id"]) == ("IMPORT", "IMPORTED", iid)
    assert r1["employee_id"] == "EMP-0001" and r1["period_id"] == PERIOD.period_id
    assert D(str(r1["regular_days"])) == D("11") and D(str(r1["ot_hours"])) == D("2.5")
    assert D(str(r1["late_minutes"])) == D("15") and D(str(r1["absences"])) == D("0")
    log = repo.read_all("Attendance_Import_Logs")
    assert len(log) == 1
    assert log[0]["file_hash"] == hashlib.sha256(f.read_bytes()).hexdigest()
    assert log[0]["import_id"] == iid and log[0]["imported_by"] == "hr1"
    assert log[0]["file_name"] == "in.xlsx" and log[0]["status"] == "CONFIRMED"
    assert (log[0]["total_rows"], log[0]["accepted_rows"], log[0]["rejected_rows"]) == (2, 2, 0)
    # next import gets next id
    f2 = _file(tmp_path, [["EMP-0003", 5, 0, 0]], "in2.xlsx")
    assert confirm(validate(f2, MAPPING, PERIOD, repo), "hr1") == "IMP-000002"
    assert repo.read_all("Attendance_Records")[2]["attendance_id"] == "ATT-000003"


def test_import_creates_no_payroll_record(tmp_path, repo):
    f = _file(tmp_path, [["EMP-0001", 10, 0, 0]])
    confirm(validate(f, MAPPING, PERIOD, repo), "hr1")
    assert repo.read_all("Payroll_Records") == []


def test_xlsm_rejected(tmp_path, repo):
    f = _file(tmp_path, [["EMP-0001", 10, 0, 0]], "in.xlsm")
    with pytest.raises(ValueError, match="xlsx"):
        validate(f, MAPPING, PERIOD, repo)
    with pytest.raises(ValueError, match="xlsx"):
        preview(f)


def test_missing_mapped_column_is_error(tmp_path, repo):
    f = _file(tmp_path, [["EMP-0001", 10, 0, 0]])
    rep = validate(f, {**MAPPING, "nd_hours": "Night"}, PERIOD, repo)
    assert any(e.field == "nd_hours" for e in rep.errors)


def test_confirm_uses_exactly_one_save(tmp_path, repo):
    rep = validate(_file(tmp_path, [["EMP-0001", 10, 0, 0]]), MAPPING, PERIOD, repo)
    calls = []
    orig = repo._save_atomic
    repo._save_atomic = lambda wb: (calls.append(1), orig(wb))[1]
    iid = confirm(rep, "hr1")
    assert len(calls) == 1
    assert [r["import_id"] for r in repo.read_all("Attendance_Records")] == [iid]
    assert [r["import_id"] for r in repo.read_all("Attendance_Import_Logs")] == [iid]


def test_confirm_save_failure_leaves_nothing_and_not_consumed(tmp_path, repo):
    rep = validate(_file(tmp_path, [["EMP-0001", 10, 0, 0]]), MAPPING, PERIOD, repo)

    def boom(wb):
        raise OSError("disk full")

    repo._save_atomic = boom
    with pytest.raises(OSError):
        confirm(rep, "hr1")
    fresh = ExcelRepository(repo.path, tmp_path / "backups")
    assert fresh.read_all("Attendance_Records") == []
    assert fresh.read_all("Attendance_Import_Logs") == []
    assert rep.confirmed_import_id is None


def test_confirm_rechecks_stale_duplicate(tmp_path, repo):
    rep = validate(_file(tmp_path, [["EMP-0001", 10, 0, 0], ["EMP-0002", 10, 0, 0]]),
                   MAPPING, PERIOD, repo)
    repo.append("Attendance_Records", {"attendance_id": "ATT-000001", "employee_id": "EMP-0002",
                                       "period_id": PERIOD.period_id, "source": "MANUAL"})
    with pytest.raises(ValueError, match="changed"):
        confirm(rep, "hr1")
    assert len(repo.read_all("Attendance_Records")) == 1
    assert repo.read_all("Attendance_Import_Logs") == []


def test_confirm_rechecks_finalized_in_between(tmp_path, repo):
    rep = validate(_file(tmp_path, [["EMP-0001", 10, 0, 0]]), MAPPING, PERIOD, repo)
    repo.append("Payroll_Records", {"payroll_id": "P1", "employee_id": "EMP-0001",
                                    "period_id": PERIOD.period_id, "status": "FINALIZED",
                                    "net_pay": 98765})
    with pytest.raises(ValueError) as exc:
        confirm(rep, "hr1")
    assert "98765" not in str(exc.value) and "EMP-0001" not in str(exc.value)
    assert repo.read_all("Attendance_Records") == []


def test_double_confirm_refused(tmp_path, repo):
    rep = validate(_file(tmp_path, [["EMP-0001", 10, 0, 0]]), MAPPING, PERIOD, repo)
    iid = confirm(rep, "hr1")
    assert rep.confirmed_import_id == iid
    with pytest.raises(ValueError, match="already"):
        confirm(rep, "hr1")
    assert len(repo.read_all("Attendance_Records")) == 1


def test_confirm_zero_rows_refused(tmp_path, repo):
    rep = validate(_file(tmp_path, [[None, None, None, None]]), MAPPING, PERIOD, repo)
    assert rep.errors == [] and rep.rows_ok == 0
    with pytest.raises(ValueError):
        confirm(rep, "hr1")
    assert repo.read_all("Attendance_Import_Logs") == []


def test_unknown_employee_text_masked(tmp_path, repo):
    rep = validate(_file(tmp_path, [["123-45-6789012", 10, 0, 0]]), MAPPING, PERIOD, repo)
    assert rep.errors[0].employee_id == "***9012"
    assert "123-45" not in rep.errors[0].employee_id


def test_days_exceeding_period_length_flagged(tmp_path, repo):
    rep = validate(_file(tmp_path, [["EMP-0001", LEN + 1, 0, 0], ["EMP-0002", LEN, 0, 0]]),
                   MAPPING, PERIOD, repo)
    assert [(e.row, e.field) for e in rep.errors] == [(2, "regular_days")]
    assert rep.rows_ok == 1
