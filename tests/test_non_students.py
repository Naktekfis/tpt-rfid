"""Daftar non-mahasiswa: NM ids, validation, any card, and the
admin list / analytics treating them as non-students."""

from __future__ import annotations

import pytest

import app as app_module
from tests.conftest import admin_session, linked_phone
from tests.test_nfc_policy import EMONEY, make_policy
from utils.models import BorrowerProfile

PERSON = dict(
    kind="non", category="Dosen", name="Dr. Budi Santoso", email="budi@itb.ac.id"
)


@pytest.fixture()
def policy(database, monkeypatch):
    policy = make_policy()
    monkeypatch.setattr(app_module.nfc_service, "policy", policy)
    monkeypatch.setattr(app_module, "card_policy", policy)
    return policy


def register(client, uid="04:c0:ff:ee", **form):
    res = client.post("/api/admin/nfc/phone-capture", json={"uid": uid})
    assert res.status_code == 200, res.get_json()
    return client.post(
        "/api/register",
        data=dict(PERSON, phone_token=linked_phone(client, None), nfc_token=res.get_json()["token"], **form),
    )


def test_registers_with_nm_id_and_profile(client, database, policy):
    admin_session(client)
    res = register(client, unit="KK Instrumentasi")
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["student"]["nim"] == "NM0001"
    second = register(client, uid="04:c0:ff:01", name="Ayu", category="Tendik")
    assert second.get_json()["student"]["nim"] == "NM0002"
    student = database.get_student_by_nfc("04C0FFEE")
    assert student["email"] == "budi@itb.ac.id"
    assert BorrowerProfile.query.count() == 2
    listed = {s["nim"]: s for s in database.get_students_admin()}
    assert listed["NM0001"]["category"] == "Dosen"
    assert listed["NM0001"]["unit"] == "KK Instrumentasi"
    assert listed["NM0001"]["phone_linked"]
    # Any chip an admin registered opens the station (no KTM check).
    app_module.nfc_reader.simulate_scan("04C0FFEE", EMONEY)
    assert app_module.station.state_dict()["state"] == "session"


@pytest.mark.parametrize(
    "bad",
    [
        {"category": "Mahasiswa"},
        {"name": ""},
        {"email": "budi"},
        {"email": ""},
        {"unit": "x" * 201},
    ],
)
def test_validation(client, database, policy, bad):
    admin_session(client)
    res = register(client, **bad)
    assert res.status_code == 400
    assert database.get_student_by_nfc("04C0FFEE") is None


def test_page_admin_only(client):
    assert client.get("/admin/register/non").status_code != 200
    admin_session(client)
    page = client.get("/admin/register/non").get_data(as_text=True)
    assert "Daftar non-mahasiswa" in page and 'id="nm-email"' in page
    assert "listUrl: \"/admin/students?tab=non\"" in page and "registration-done" not in page
    students = client.get("/admin/students?tab=non").get_data(as_text=True)
    assert "Non-mahasiswa" in students and "Daftar NIM" not in students
    roster = client.get("/admin/students").get_data(as_text=True)
    assert 'id="roster-open"' in roster and '<dialog class="dialog dialog--wide sheet" id="roster-dialog"' in roster
