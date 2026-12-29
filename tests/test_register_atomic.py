"""A registration that fails late leaves nothing behind (audit 2026-12-29: B-09)."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import OperationalError

import app as app_module
from tests.conftest import add_roster, admin_session, linked_phone
from utils.models import (
    DeletedStudent,
    NFCCardProfile,
    PhoneCredential,
    Student,
    StudentNFCCard,
    db,
)

NIM = "13312345"
REMOTE = {"REMOTE_ADDR": "10.42.0.1"}  # a remote admin sends a photo too


def _locked(*args, **kwargs):
    raise OperationalError("write", {}, Exception("database is locked"))


@pytest.fixture()
def register(client, monkeypatch):
    add_roster(NIM)
    admin_session(client)
    monkeypatch.setattr(app_module.photo_capture, "preview", lambda *a: b"\xff\xd8jpeg")

    def post(phone_token=None):
        capture = client.post("/api/admin/nfc/phone-capture", json={"uid": "04:c0:ff:ee"})
        return client.post(
            "/api/register",
            data={
                "nim": NIM,
                "phone_token": phone_token or linked_phone(client, NIM),
                "nfc_token": capture.get_json()["token"],
            },
            environ_base=REMOTE,
        )

    return post


def counts():
    db.session.expire_all()
    return [m.query.count() for m in (Student, StudentNFCCard, NFCCardProfile, PhoneCredential)]


@pytest.mark.parametrize("step", ["profile", "passkey", "photo"])
def test_a_failed_step_keeps_nothing_and_can_be_retried(register, monkeypatch, step):
    target, name = {
        "profile": (app_module.database, "save_nfc_profile"),
        "passkey": (app_module, "save_phone"),
        "photo": (app_module.database, "update_student_photo"),
    }[step]
    with monkeypatch.context() as patched:
        patched.setattr(target, name, _locked)
        assert register().status_code == 500
    assert counts() == [0, 0, 0, 0]
    res = register()
    assert res.status_code == 200, res.get_json()
    assert counts() == [1, 1, 1, 1]
    assert Student.query.one().photo_data


def test_a_failed_restore_keeps_the_account_deleted(register, monkeypatch):
    res = register()
    assert res.status_code == 200, res.get_json()
    student_id = res.get_json()["student"]["student_id"]
    assert app_module.database.delete_student(int(student_id)) == "ok"
    with monkeypatch.context() as patched:
        patched.setattr(app_module, "save_phone", _locked)
        assert register().status_code == 500
    db.session.expire_all()
    assert db.session.get(DeletedStudent, int(student_id)) is not None
    assert register().status_code == 200
