from __future__ import annotations

import app as app_module
from tests.conftest import add_roster, admin_session
from utils.nfc_policy import MSG_BROKEN, MSG_NOT_KTM, CardPolicy

KTM = {"atqa": "0004", "sak": 0x28, "ats": "0D78007003990200D103042201"}
KTM_B = {"atqa": "0004", "sak": 0x28, "ats": "0D7800A10257694C4C20230307"}
EMONEY = {"atqa": "0004", "sak": 0x28, "ats": "0C788071024D49464152452B"}
SPECIAL_UID = "04A1B2C3"
SPECIAL_NIM = "13323018"
FORM = dict(
    name="Sintetis", nim="13387654", email="test@example.com", phone="08123456789"
)
OTHER_NIM = "13387655"


def make_policy():
    base = CardPolicy(pepper="test-pepper")
    return CardPolicy(
        pepper="test-pepper",
        special_uid_hmac=base.digest("uid", SPECIAL_UID),
        special_nim_hmac=base.digest("nim", SPECIAL_NIM),
    )


def test_ats_not_just_sak_identifies_a_ktm():
    policy = make_policy()
    assert policy.check_tap({"uid": "01020304", "card": KTM}) is None
    assert policy.check_tap({"uid": "01020304", "card": KTM_B}) is None
    assert policy.check_tap({"uid": "01020304", "card": EMONEY}) == MSG_NOT_KTM
    assert (
        policy.check_tap({"uid": "01020304", "card": dict(KTM, ats="")}) == MSG_NOT_KTM
    )
    assert policy.check_tap({"uid": "01020304", "card": None}) is None  # mock tap


def test_special_card_is_limited_to_one_nim_and_digests_hide_both():
    policy = make_policy()
    event = {"uid": SPECIAL_UID, "card": EMONEY}
    assert policy.check_tap(event) is None
    assert policy.check_student(SPECIAL_UID, SPECIAL_NIM) is None
    assert policy.check_student(SPECIAL_UID, "13323019") == MSG_BROKEN
    assert policy.check_student("01020304", "13323019") is None
    assert not CardPolicy(pepper="other").is_special(SPECIAL_UID)
    assert SPECIAL_UID not in policy._uid_hmac and SPECIAL_NIM not in policy._nim_hmac


def test_policy_disabled_or_unconfigured_never_exempts_anything():
    assert CardPolicy(enforce=False).check_tap({"uid": "01", "card": EMONEY}) is None
    assert not CardPolicy().is_special(SPECIAL_UID)


def test_registration_refuses_non_ktm_then_accepts_ktm(reg_admin, monkeypatch):
    client = reg_admin
    monkeypatch.setattr(app_module.nfc_service, "policy", make_policy())
    token = client.post("/api/nfc/registration/start").get_json()["token"]
    app_module.nfc_reader.simulate_scan("01020304", EMONEY)
    state = client.get("/api/nfc/registration").get_json()
    assert not state["ready"] and state["rejected"] == MSG_NOT_KTM
    app_module.nfc_reader.simulate_scan("05060708", KTM)
    state = client.get("/api/nfc/registration").get_json()
    assert state["ready"] and state["rejected"] is None
    assert (
        client.post("/api/register", data=dict(FORM, nfc_token=token)).status_code
        == 200
    )


def test_special_card_registers_only_for_its_nim(reg_admin, database, monkeypatch):
    client = reg_admin
    monkeypatch.setattr(app_module.nfc_service, "policy", make_policy())
    monkeypatch.setattr(app_module, "card_policy", make_policy())
    token = client.post("/api/nfc/registration/start").get_json()["token"]
    app_module.nfc_reader.simulate_scan(SPECIAL_UID, EMONEY)
    wrong = client.post("/api/register", data=dict(FORM, nfc_token=token))
    assert wrong.status_code == 409 and wrong.get_json()["error"] == MSG_BROKEN
    assert database.get_student_by_nfc(SPECIAL_UID) is None
    right = client.post(
        "/api/register", data=dict(FORM, nim=SPECIAL_NIM, nfc_token=token)
    )
    assert right.status_code == 200
    assert database.get_student_by_nfc(SPECIAL_UID)


def test_kiosk_refuses_non_ktm_tap(app, monkeypatch):
    monkeypatch.setattr(app_module.nfc_service, "policy", make_policy())
    app_module.nfc_reader.simulate_scan("01020304", EMONEY)
    assert app_module.kiosk.state_dict()["state"] == "unknown_card"


def test_refusal_is_logged_without_the_uid(app, monkeypatch, caplog):
    monkeypatch.setattr(app_module.nfc_service, "policy", make_policy())
    with caplog.at_level("INFO"):
        app_module.nfc_reader.simulate_scan("0A0B0C0D", EMONEY)
    assert "ATS=0C788071024D49464152452B" in caplog.text
    assert "0A0B0C0D" not in caplog.text


def policy_with_db(database):
    policy = make_policy()
    policy.lookup = database.get_card_exception
    return policy


def test_admin_registers_with_other_card_in_one_submit(
    reg_admin, database, monkeypatch
):
    client = reg_admin
    policy = policy_with_db(database)
    monkeypatch.setattr(app_module.nfc_service, "policy", policy)
    monkeypatch.setattr(app_module, "card_policy", policy)
    token = client.post("/api/admin/cards/start").get_json()["token"]
    app_module.nfc_reader.simulate_scan("0A0B0C0D", EMONEY)
    res = client.post(
        "/api/register", data=dict(FORM, nfc_token=token, card_exception="other")
    )
    assert res.status_code == 200, res.get_json()
    assert database.get_student_by_nfc("0A0B0C0D")["nim"] == FORM["nim"]
    assert [c["kind"] for c in database.list_card_exceptions()] == ["other"]
    # The card now opens a kiosk session for that student only.
    assert policy.check_tap({"uid": "0A0B0C0D", "card": EMONEY}) is None
    assert policy.check_student("0A0B0C0D", OTHER_NIM) == MSG_BROKEN
    app_module.nfc_reader.simulate_scan("0A0B0C0D", EMONEY)
    assert app_module.kiosk.state_dict()["state"] == "session"


def test_admin_binds_another_card_to_an_account_and_ktm_kind_is_gone(
    client, database, student, monkeypatch
):
    policy = policy_with_db(database)
    monkeypatch.setattr(app_module.nfc_service, "policy", policy)
    admin_session(client)
    token = client.post("/api/admin/cards/start").get_json()["token"]
    app_module.nfc_reader.simulate_scan("0A0B0C0D", EMONEY)
    url = f"/api/admin/students/{student['student_id']}/nfc"
    assert client.post(url, json={"nfc_token": token, "card_exception": "ktm"}).status_code == 400
    res = client.post(url, json={"nfc_token": token, "card_exception": "other"})
    assert res.status_code == 200, res.get_json()
    assert database.get_student_by_nfc("0A0B0C0D")["nim"] == student["nim"]
    assert policy.check_tap({"uid": "0A0B0C0D", "card": EMONEY}) is None


def test_registration_is_admin_only_and_ktm_is_not_an_exception_kind(
    client, database, monkeypatch
):
    policy = policy_with_db(database)
    monkeypatch.setattr(app_module.nfc_service, "policy", policy)
    monkeypatch.setattr(app_module, "card_policy", policy)
    assert client.post("/api/admin/cards/start").status_code == 401
    assert client.post("/api/nfc/registration/start").status_code == 401
    assert client.post("/api/register", data=FORM).status_code == 401
    add_roster(FORM["nim"])
    admin_session(client)
    token = client.post("/api/nfc/registration/start").get_json()["token"]
    app_module.nfc_reader.simulate_scan("05060708", KTM)
    res = client.post(
        "/api/register", data=dict(FORM, nfc_token=token, card_exception="ktm")
    )
    assert res.status_code == 400
    assert database.list_card_exceptions() == []
    assert database.get_student_by_nim(FORM["nim"]) is None


def test_session_entries_carry_a_wib_time(client, student, tool, database):
    app_module.kiosk.start_session(student)
    from utils.kiosk import _entry

    entry = _entry(
        {"transaction_id": 1, "tool_id": 1, "tool_name": "x", "due_at": None}
    )
    assert len(entry["at"]) >= 16 and "Z" not in entry["at"]
