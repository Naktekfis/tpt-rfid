"""Phone passkey login: tokens, station QR states and the WebAuthn routes.

A fake P-256 authenticator (cryptography + cbor2) makes real registration and
assertion responses, so the webauthn library checks rp id, origin, challenge,
user verification and the signature for real.
"""

import base64
import hashlib
import json
import os

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

import app as app_module
import routes.phone_routes as phone_routes
from tests.conftest import admin_session
from utils.helpers import client_ip
from utils.models import PhoneCredential
from utils.phone_login import PhoneLogin

RP_ID = app_module.app.config["WEBAUTHN_RP_ID"]
ORIGIN = app_module.app.config["WEBAUTHN_ORIGIN"]


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class FakePhone:
    """One passkey on a phone."""

    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(16)
        self.count = 0
        self.user_handle = b""

    def _client_data(self, kind, challenge, origin):
        return json.dumps(
            {"type": kind, "challenge": challenge, "origin": origin}
        ).encode()

    def create(self, options, origin=ORIGIN):
        nums = self.key.public_key().public_numbers()
        cose = cbor2.dumps(
            {
                1: 2,
                3: -7,
                -1: 1,
                -2: nums.x.to_bytes(32, "big"),
                -3: nums.y.to_bytes(32, "big"),
            }
        )
        self.user_handle = base64.urlsafe_b64decode(options["user"]["id"] + "==")
        auth = (
            hashlib.sha256(options["rp"]["id"].encode()).digest()
            + bytes([0x45])  # UP | UV | AT
            + (0).to_bytes(4, "big")
            + bytes(16)
            + len(self.cred_id).to_bytes(2, "big")
            + self.cred_id
            + cose
        )
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth})
        cdata = self._client_data("webauthn.create", options["challenge"], origin)
        return {
            "id": b64(self.cred_id),
            "rawId": b64(self.cred_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64(cdata),
                "attestationObject": b64(att),
                "transports": ["internal", "hybrid"],
            },
        }

    def get(self, options, origin=ORIGIN):
        self.count += 1
        auth = (
            hashlib.sha256(options["rpId"].encode()).digest()
            + bytes([0x05])  # UP | UV
            + self.count.to_bytes(4, "big")
        )
        cdata = self._client_data("webauthn.get", options["challenge"], origin)
        sig = self.key.sign(
            auth + hashlib.sha256(cdata).digest(), ec.ECDSA(hashes.SHA256())
        )
        return {
            "id": b64(self.cred_id),
            "rawId": b64(self.cred_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64(cdata),
                "authenticatorData": b64(auth),
                "signature": b64(sig),
                "userHandle": b64(self.user_handle),
            },
        }


# ---- PhoneLogin tokens ----


def test_station_token_rotates_after_30s_and_is_one_time():
    clock = Clock()
    p = PhoneLogin(clock=clock)
    tok, left = p.station_token()
    assert left == 30 and p.station_token()[0] == tok
    assert p.station_status(tok) == "valid"
    clock.t += 30
    new, _ = p.station_token()
    assert new != tok
    assert p.station_status(tok) == "expired"  # recently rotated, not unknown
    assert p.station_status("nope") == "unknown"
    assert p.consume_station(new) is True
    assert p.consume_station(new) is False
    assert p.station_status(new) == "expired"
    assert p.station_token()[0] != new  # used: the station shows a new one
    clock.t += 30 + 301
    p.station_token()
    assert p.station_status(tok) == "unknown"  # forgotten after a while


def test_link_token_expires_and_is_bound_to_owner():
    clock = Clock()
    p = PhoneLogin(clock=clock)
    tok, left = p.start_link(7, "admin-a")
    assert left == 120 and p.link(tok).student_id == 7
    assert p.link_status(tok, "admin-a") == "pending"
    assert p.link_status(tok, "admin-b") == "expired"
    clock.t += 120
    assert p.link(tok) is None and p.link_status(tok, "admin-a") == "expired"


def test_challenge_is_taken_once_and_expires():
    clock = Clock()
    p = PhoneLogin(clock=clock)
    p.put_challenge("p", "t", b"c")
    assert p.take_challenge("p", "t") == b"c"
    assert p.take_challenge("p", "t") is None
    p.put_challenge("p", "t", b"c")
    clock.t += 120
    assert p.take_challenge("p", "t") is None


# ---- station QR states ----


@pytest.fixture()
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(app_module.station, "_clock", c)
    return c


@pytest.fixture()
def phone(clock, monkeypatch):
    """The app's PhoneLogin, emptied and on the test clock."""
    p = app_module.phone_login
    p.__init__(clock=clock)
    monkeypatch.setattr(phone_routes, "qr_png", lambda text: b"png")
    monkeypatch.setattr(
        phone_routes, "render_template", lambda name, **kw: json.dumps([name, kw])
    )
    yield p
    p.__init__()


def test_qr_login_times_out_and_notice_returns_to_qr(app, clock):
    station = app_module.station
    assert station.qr_open() is True
    st = station.state_dict()
    assert st["state"] == "qr_login" and st["qr_ends_in"] == 60
    assert station.qr_notice("qr_expired") is True
    st = station.state_dict()
    assert st["state"] == "qr_expired" and st["notice_ends_in"] == 4
    clock.t += 4
    assert station.state_dict()["state"] == "qr_login"
    clock.t += 59
    assert station.state_dict()["state"] == "qr_login"
    clock.t += 1
    assert station.state_dict()["state"] == "idle"
    assert station.qr_notice("phone_unlinked") is False  # not in the QR flow


def test_ktm_tap_during_qr_login_starts_a_session(app, clock, database, student):
    database.bind_student_nfc(student["student_id"], "04AABBCC")
    station = app_module.station
    station.qr_open()
    assert station.on_card("04AABBCC") == "session"


def test_station_qr_only_on_station_and_in_qr_login(client, phone):
    assert client.get("/api/station/qr").status_code == 409
    app_module.station.qr_open()
    remote = client.get("/api/station/qr", headers={"X-Forwarded-For": "1.2.3.4"})
    assert remote.status_code == 403
    data = client.get("/api/station/qr").get_json()
    assert data["url"].startswith(app_module.app.config["PHONE_BASE_URL"] + "/p/")
    assert data["qr"].startswith("data:image/png;base64,") and data["expires_in"] == 30


# ---- passkey routes ----


def _link_phone(client, student, fake):
    admin_session(client)
    start = client.post(
        "/api/admin/phone-link/start", json={"student_id": student["student_id"]}
    ).get_json()
    token = start["token"]
    assert start["url"].endswith("/t/" + token)
    page = json.loads(client.get("/t/" + token).get_data(as_text=True))
    assert page == ["phone_link.html", {"token": token, "first_name": "Budi"}]
    opts = client.post("/t/%s/options" % token).get_json()
    res = client.post("/t/%s/register" % token, json=fake.create(opts))
    assert res.get_json() == {"ok": True, "name": "Budi"}
    status = client.get("/api/admin/phone-link/%s/status" % token).get_json()
    assert status == {"status": "done"}
    return token


def _station_token(client):
    app_module.station.qr_open()
    return client.get("/api/station/qr").get_json()["url"].rsplit("/", 1)[1]


def test_link_then_login_starts_session(client, phone, student):
    fake = FakePhone()
    _link_phone(client, student, fake)
    cred = PhoneCredential.query.one()
    assert cred.transports == "internal,hybrid" and cred.revoked_at is None
    token = _station_token(client)
    page = client.get("/p/" + token)  # a link preview: consumes nothing
    assert json.loads(page.get_data(as_text=True)) == [
        "phone_login.html",
        {"token": token},
    ]
    assert phone.station_status(token) == "valid"
    opts = client.post("/p/%s/options" % token).get_json()
    assert opts["rpId"] == RP_ID and opts["userVerification"] == "required"
    res = client.post("/p/%s/verify" % token, json=fake.get(opts))
    assert res.get_json() == {"ok": True, "name": "Budi"}
    st = app_module.station.state_dict()
    assert st["state"] == "session" and st["via"] == "passkey"
    assert PhoneCredential.query.one().sign_count == 1
    assert phone.station_status(token) == "expired"  # used once


def test_wrong_origin_is_invalid(client, phone, student):
    fake = FakePhone()
    _link_phone(client, student, fake)
    token = _station_token(client)
    opts = client.post("/p/%s/options" % token).get_json()
    res = client.post(
        "/p/%s/verify" % token, json=fake.get(opts, origin="https://evil.example")
    )
    assert res.status_code == 400 and res.get_json()["error"] == "invalid"
    assert app_module.station.state_dict()["state"] == "qr_login"
    assert phone.station_status(token) == "valid"  # a bad try does not burn it


def test_unknown_and_revoked_credentials_are_unlinked(client, phone, student):
    stranger = FakePhone()
    token = _station_token(client)
    opts = client.post("/p/%s/options" % token).get_json()
    res = client.post("/p/%s/verify" % token, json=stranger.get(opts))
    assert res.status_code == 404 and res.get_json() == {
        "ok": False,
        "error": "unlinked",
    }
    assert app_module.station.state_dict()["state"] == "phone_unlinked"

    fake = FakePhone()
    _link_phone(client, student, fake)
    assert client.post(
        "/api/admin/students/%s/phone/revoke" % student["student_id"]
    ).get_json() == {"ok": True}
    token = _station_token(client)
    opts = client.post("/p/%s/options" % token).get_json()
    res = client.post("/p/%s/verify" % token, json=fake.get(opts))
    assert res.status_code == 404 and res.get_json()["error"] == "unlinked"
    assert app_module.station.state_dict()["state"] == "phone_unlinked"


def test_account_deleted_right_before_the_session_is_refused(
    client, phone, student, monkeypatch
):
    fake = FakePhone()
    _link_phone(client, student, fake)
    token = _station_token(client)
    opts = client.post("/p/%s/options" % token).get_json()
    station, deleted = app_module.station, []

    def settle():  # after the verification, before start_session has the lock
        if not deleted:
            deleted.append(
                app_module.database.delete_student(int(student["student_id"]))
            )
        return True

    monkeypatch.setattr(station, "settle", settle)
    res = client.post("/p/%s/verify" % token, json=fake.get(opts))
    assert deleted == ["ok"]
    assert res.status_code == 404 and res.get_json()["error"] == "unlinked"
    assert station.state_dict()["state"] == "phone_unlinked"


def test_relink_revokes_the_old_passkey(client, phone, student):
    _link_phone(client, student, FakePhone())
    _link_phone(client, student, FakePhone())
    rows = PhoneCredential.query.order_by(PhoneCredential.id).all()
    assert rows[0].revoked_at is not None and rows[1].revoked_at is None


def test_expired_station_token_is_410_with_notice(client, phone, clock):
    token = _station_token(client)
    clock.t += 30
    client.get("/api/station/qr")  # the station rotates
    res = client.post("/p/%s/options" % token)
    assert res.status_code == 410 and res.get_json() == {
        "ok": False,
        "error": "expired",
    }
    assert app_module.station.state_dict()["state"] == "qr_expired"
    clock.t += 4
    assert app_module.station.state_dict()["state"] == "qr_login"
    # a token never issued: expired, but the station shows nothing
    assert client.post("/p/never/options").status_code == 410
    assert app_module.station.state_dict()["state"] == "qr_login"


def test_late_verify_within_challenge_window_still_works(client, phone, clock, student):
    """Face ID may take longer than the 30 s QR: a challenge issued in time counts."""
    fake = FakePhone()
    _link_phone(client, student, fake)
    token = _station_token(client)
    opts = client.post("/p/%s/options" % token).get_json()
    clock.t += 45
    res = client.post("/p/%s/verify" % token, json=fake.get(opts))
    assert res.get_json()["ok"] is True


@pytest.mark.parametrize("reopen", [False, True])
def test_verify_after_cancel_never_opens_a_session(client, phone, student, reopen):
    """The user left the QR screen: the phone finishing later is too late, also
    when the next user already has a new QR up."""
    fake = FakePhone()
    _link_phone(client, student, fake)
    token = _station_token(client)
    opts = client.post("/p/%s/options" % token).get_json()
    assert client.post("/api/station/qr/cancel").status_code == 200
    if reopen:
        assert _station_token(client) != token
    res = client.post("/p/%s/verify" % token, json=fake.get(opts))
    assert res.status_code == 410 and res.get_json()["error"] == "expired"
    state = app_module.station.state_dict()["state"]
    assert state == ("qr_login" if reopen else "idle")
    assert client.post("/p/%s/options" % token).status_code == 410


def test_scan_near_the_screen_timeout_can_still_finish(client, phone, clock, student):
    """Asking for options is activity: the QR screen stays for the phone."""
    fake = FakePhone()
    _link_phone(client, student, fake)
    _station_token(client)
    clock.t += 55
    token = client.get("/api/station/qr").get_json()["url"].rsplit("/", 1)[1]
    opts = client.post("/p/%s/options" % token).get_json()
    clock.t += 20
    res = client.post("/p/%s/verify" % token, json=fake.get(opts))
    assert res.get_json()["ok"] is True


def test_link_token_expired_and_admin_only(client, phone, clock, student):
    res = client.post(
        "/api/admin/phone-link/start",
        json={"student_id": student["student_id"]},
        headers={"Accept": "application/json"},
    )
    assert res.status_code == 401
    admin_session(client)
    token = client.post(
        "/api/admin/phone-link/start", json={"student_id": student["student_id"]}
    ).get_json()["token"]
    clock.t += 121
    res = client.post("/t/%s/options" % token)
    assert res.status_code == 410 and res.get_json()["error"] == "expired"
    assert client.get("/api/admin/phone-link/%s/status" % token).get_json() == {
        "status": "expired"
    }


def test_rate_limit_key_prefers_cloudflare_header(app):
    loop = {"REMOTE_ADDR": "127.0.0.1"}
    with app.test_request_context(headers={"CF-Connecting-IP": "203.0.113.9"}, environ_base=loop):
        assert client_ip() == "203.0.113.9"
    lan = {"REMOTE_ADDR": "192.168.1.5"}  # a LAN client cannot forge the header
    with app.test_request_context(headers={"CF-Connecting-IP": "203.0.113.9"}, environ_base=lan):
        assert client_ip() == "192.168.1.5"
    with app.test_request_context(environ_base={"REMOTE_ADDR": "198.51.100.1"}):
        assert client_ip() == "198.51.100.1"


def test_verify_while_a_session_runs_is_busy(client, phone, student):
    fake = FakePhone()
    _link_phone(client, student, fake)
    token = _station_token(client)
    opts = client.post("/p/%s/options" % token).get_json()
    assert app_module.station.start_session(student, via="ktm")
    res = client.post("/p/%s/verify" % token, json=fake.get(opts))
    assert res.status_code == 409 and res.get_json()["error"] == "busy"


def test_phone_linked_while_registering_then_login(client, phone, database):
    """The account does not exist while the form is open: the passkey waits
    in the link (user handle = NIM) until /api/register saves it."""
    from tests.conftest import add_roster

    add_roster("13312345", name="Dimas Pratama")
    admin_session(client)
    start = client.post("/api/admin/phone-link/start", json={"nim": "13312345"})
    token = start.get_json()["token"]
    page = json.loads(client.get("/t/" + token).get_data(as_text=True))
    assert page[1]["first_name"] == "Dimas"
    fake = FakePhone()
    opts = client.post("/t/%s/options" % token).get_json()
    assert opts["user"]["name"] == "13312345"
    assert client.post("/t/%s/register" % token, json=fake.create(opts)).get_json()["ok"]
    assert PhoneCredential.query.count() == 0  # not saved before Daftar
    nfc = client.post("/api/admin/cards/start").get_json()["token"]
    app_module.nfc_reader.simulate_scan("0A0B0C0D")
    res = client.post(
        "/api/register", data={"nim": "13312345", "nfc_token": nfc, "phone_token": token}
    )
    assert res.status_code == 200, res.get_json()
    station = _station_token(client)
    opts = client.post("/p/%s/options" % station).get_json()
    res = client.post("/p/%s/verify" % station, json=fake.get(opts))
    assert res.get_json() == {"ok": True, "name": "Dimas"}


def test_registration_link_refuses_unknown_or_taken_nim(client, phone, student):
    admin_session(client)
    url = "/api/admin/phone-link/start"
    assert client.post(url, json={"nim": "13399999"}).status_code == 400
    assert client.post(url, json={"kind": "non", "name": ""}).status_code == 400
    non = client.post(url, json={"kind": "non", "name": "Dr. Hendra"}).get_json()
    assert phone.link(non["token"]).nim == "NM0001"
