import re
from datetime import date
from decimal import Decimal

import openpyxl
import pytest

from payroll.repository.excel_repository import ExcelRepository, WorkbookLocked
from payroll.repository.schema import create_workbook


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "payroll.xlsx"
    create_workbook(path)
    return ExcelRepository(path, tmp_path / "backups")


def test_read_all_empty(repo):
    assert repo.read_all("Users") == []


def test_append_then_read(repo):
    repo.append("Users", {"user_id": "U1", "username": "hr", "role": "HR"})
    rows = repo.read_all("Users")
    assert len(rows) == 1
    assert rows[0]["user_id"] == "U1"
    assert rows[0]["full_name"] is None


def test_append_decimal_and_date_round_trip(repo):
    repo.append(
        "Employees",
        {"employee_id": "E1", "daily_rate": Decimal("610.50"), "date_hired": date(2024, 1, 15)},
    )
    row = repo.read_all("Employees")[0]
    assert Decimal(str(row["daily_rate"])) == Decimal("610.50")
    assert row["date_hired"].date() == date(2024, 1, 15)


def test_append_unknown_column_raises(repo):
    with pytest.raises(ValueError, match="bogus"):
        repo.append("Users", {"bogus": 1})


def test_unknown_sheet_raises(repo):
    with pytest.raises(ValueError):
        repo.read_all("Nope")
    with pytest.raises(ValueError):
        repo.append("Nope", {})
    with pytest.raises(ValueError):
        repo.update("Nope", "a", "b", {})


def test_update_changes_only_given_columns(repo):
    repo.append("Users", {"user_id": "U1", "username": "hr", "role": "HR"})
    repo.append("Users", {"user_id": "U2", "username": "x", "role": "HR"})
    repo.update("Users", "user_id", "U1", {"role": "Admin"})
    rows = repo.read_all("Users")
    assert rows[0]["role"] == "Admin"
    assert rows[0]["username"] == "hr"
    assert rows[1]["role"] == "HR"


def test_update_missing_key_raises(repo):
    with pytest.raises(KeyError):
        repo.update("Users", "user_id", "zzz", {"role": "x"})


def test_update_unknown_column_raises(repo):
    repo.append("Users", {"user_id": "U1"})
    with pytest.raises(ValueError, match="bogus"):
        repo.update("Users", "user_id", "U1", {"bogus": 1})
    with pytest.raises(ValueError, match="nokey"):
        repo.update("Users", "nokey", "U1", {"role": "x"})


def test_locked_workbook_refuses_write(repo, tmp_path):
    (tmp_path / "~$payroll.xlsx").write_bytes(b"")
    with pytest.raises(WorkbookLocked, match="Excel"):
        repo.append("Users", {"user_id": "U1"})
    with pytest.raises(WorkbookLocked):
        repo.update("Users", "user_id", "U1", {"role": "x"})
    assert repo.read_all("Users") == []


def test_failed_save_leaves_original_intact(repo, tmp_path, monkeypatch):
    original = (tmp_path / "payroll.xlsx").read_bytes()

    def boom(self, filename):
        with open(filename, "wb") as f:
            f.write(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(openpyxl.workbook.Workbook, "save", boom)
    with pytest.raises(OSError):
        repo.append("Users", {"user_id": "U1"})
    assert (tmp_path / "payroll.xlsx").read_bytes() == original
    assert [p.name for p in tmp_path.iterdir() if p.is_file()] == ["payroll.xlsx"]


def test_failed_replace_leaves_original_intact(repo, tmp_path, monkeypatch):
    original = (tmp_path / "payroll.xlsx").read_bytes()

    def boom(src, dst):
        raise OSError("locked")

    monkeypatch.setattr("payroll.repository.excel_repository.os.replace", boom)
    with pytest.raises(OSError):
        repo.append("Users", {"user_id": "U1"})
    assert (tmp_path / "payroll.xlsx").read_bytes() == original
    assert [p.name for p in tmp_path.iterdir() if p.is_file()] == ["payroll.xlsx"]


def test_backup_creates_timestamped_copy(repo, tmp_path):
    dest = repo.backup()
    assert dest.parent == tmp_path / "backups"
    assert re.fullmatch(r"payroll_\d{8}_\d{6}(_\d+)?\.xlsx", dest.name)
    assert dest.read_bytes() == (tmp_path / "payroll.xlsx").read_bytes()


def test_two_backups_same_second_do_not_overwrite(repo):
    a = repo.backup()
    b = repo.backup()
    assert a != b
    assert a.exists() and b.exists()


def test_read_all_skips_fully_blank_rows(repo, tmp_path):
    repo.append("Users", {"user_id": "U1"})
    wb = openpyxl.load_workbook(tmp_path / "payroll.xlsx")
    ws = wb["Users"]
    ws.cell(row=ws.max_row + 2, column=1, value="U2")  # leaves one blank row gap
    wb.save(tmp_path / "payroll.xlsx")
    wb.close()
    rows = repo.read_all("Users")
    assert [r["user_id"] for r in rows] == ["U1", "U2"]
