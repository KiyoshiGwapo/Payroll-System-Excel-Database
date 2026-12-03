"""Role checks, config verification, users, writer lock. All data is fake."""
from decimal import Decimal as D

import pytest
from test_workflow_service import A, build

from payroll.domain.tables import row_is_verified
from payroll.services.access import (
    LoginError, PermissionDenied, SecuredServices, can, open_session,
)
from payroll.services.config_service import ConfigService
from payroll.services.writer_lock import WriterBusy, WriterLock


@pytest.fixture
def repo(tmp_path):
    r = build(tmp_path)
    for i, (name, role) in enumerate(
            [("staff", "HR_STAFF"), ("boss", "HR_APPROVER"), ("root", "ADMIN")], 1):
        r.append("Users", {"user_id": f"USR-{i:04d}", "username": name, "role": role,
                           "is_active": True})
    r.append("Users", {"user_id": "USR-0004", "username": "gone", "role": "HR_STAFF",
                       "is_active": False})
    return r


def test_login_known_unknown_inactive(repo):
    assert open_session(repo, "STAFF").role == "HR_STAFF"
    with pytest.raises(LoginError):
        open_session(repo, "nobody")
    with pytest.raises(LoginError):
        open_session(repo, "gone")
    with pytest.raises(LoginError):
        open_session(repo, "")


def test_staff_can_create_and_review_but_not_finalize(repo):
    staff = open_session(repo, "staff")
    pid = staff.create_payroll("EMP-0001", A)
    staff.review(pid)
    with pytest.raises(PermissionDenied):
        staff.finalize(pid)
    with pytest.raises(PermissionDenied):
        staff.return_to_draft(pid)
    with pytest.raises(PermissionDenied):
        staff.audit_log()


def test_approver_finalizes_and_adjusts_and_reads_audit(repo):
    staff, boss = open_session(repo, "staff"), open_session(repo, "boss")
    pid = staff.create_payroll("EMP-0001", A)
    staff.review(pid)
    boss.finalize(pid)
    boss.add_adjustment(pid, "other_earnings", D("100"), "late bonus", "added")
    assert boss.effective_value(pid, "other_earnings") == D("100.00")
    assert boss.audit_log()


def test_admin_has_full_access(repo):
    root = open_session(repo, "root")
    for action in ("edit_draft", "review", "finalize", "adjust", "return_to_draft",
                   "manage_settings", "manage_users", "view_audit"):
        assert root.can(action)
    assert root.audit_log() is not None
    assert root.config_rows("Salary_Rules")


def test_staff_denied_settings_and_users(repo):
    staff = open_session(repo, "staff")
    with pytest.raises(PermissionDenied):
        staff.set_verified("Salary_Rules", 0, True)
    with pytest.raises(PermissionDenied):
        staff.add_user("x", "X", "ADMIN")


def test_unknown_role_rejected(repo):
    with pytest.raises(ValueError):
        SecuredServices(repo, "u", "SUPERUSER")
    assert not can("SUPERUSER", "view")


def test_verify_checkbox_records_user_and_time(tmp_path):
    r = build(tmp_path, verified=False)
    r.append("Users", {"user_id": "USR-0001", "username": "root", "role": "ADMIN",
                       "is_active": True})
    root = open_session(r, "root")
    rows = root.config_rows("SSS_Table")
    assert not row_is_verified(rows[3])
    root.set_verified("SSS_Table", 3, True)
    after = root.config_rows("SSS_Table")
    assert row_is_verified(after[3]) and after[3]["verified_by"] == "root"
    assert after[3]["verified_at"] is not None
    assert not row_is_verified(after[2]) and not row_is_verified(after[4])
    log = r.read_all("Audit_Logs")[-1]
    assert log["action"] == "CONFIG_CHANGE" and log["user_id"] == "root"
    root.set_verified("SSS_Table", 3, False)
    assert not row_is_verified(root.config_rows("SSS_Table")[3])


def test_verify_rejects_bad_input(repo):
    svc = ConfigService(repo)
    with pytest.raises(ValueError):
        svc.set_verified("Payroll_Records", 0, True, "root")
    with pytest.raises(ValueError):
        svc.set_verified("Settings", -1, True, "root")
    with pytest.raises(KeyError):
        svc.set_verified("Salary_Rules", 99, True, "root")
    with pytest.raises(ValueError):
        svc.set_verified("Salary_Rules", 0, True, " ")


def test_add_user_validates_and_rejects_duplicates(repo):
    svc = ConfigService(repo)
    uid = svc.add_user("newbie", "New B", "HR_STAFF", "root")
    assert uid == "USR-0005"
    with pytest.raises(ValueError):
        svc.add_user("NEWBIE", "Dup", "HR_STAFF", "root")
    with pytest.raises(ValueError):
        svc.add_user("x", "X", "BOSS", "root")
    with pytest.raises(ValueError):
        svc.add_user("  ", "X", "ADMIN", "root")


def test_writer_lock_blocks_second_holder(tmp_path):
    path = tmp_path / "db.xlsx"
    with WriterLock(path):
        with pytest.raises(WriterBusy):
            WriterLock(path).acquire()
    again = WriterLock(path)
    again.acquire()
    again.release()
    assert not again.path.exists()
