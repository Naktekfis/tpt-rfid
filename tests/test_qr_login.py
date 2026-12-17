from datetime import datetime, timedelta

import pytest

import app as app_module
from utils.kiosk import Kiosk
from utils.qr_login import PREFIX, QRLogin, decode_qr

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class UtcClock:
    def __init__(self):
        self.now = datetime(2026, 12, 18, 3, 0, 0)

    def __call__(self):
        return self.now


class Camera:
    def __init__(self):
        self.frame = None

    def read(self):
        return self.frame


@pytest.fixture()
def qr(app, database):
    database.create_student(
        {
            "name": "Rina",
            "nim": "13323018",
            "email": "x@example.com",
            "phone": "",
            "rfid_uid": None,
        }
    )
    sent = []
    k = Kiosk(app, database, clock=Clock())
    login = QRLogin(
        app,
        database,
        k,
        Camera(),
        lambda to, subject, text, html, png: sent.append((to, subject, html, png)),
        clock=UtcClock(),
    )
    login.sent = sent
    return login


def ask(login, nim="13323018"):
    assert login.kiosk.qr_open()
    return login.request(nim)


def qr_text(png):
    img = cv2.imdecode(np.frombuffer(png, "uint8"), cv2.IMREAD_COLOR)
    return decode_qr(img)


def test_qr_round_trip_opens_a_qr_session(qr):
    assert ask(qr) == ("sent", "13323018@mahasiswa.itb.ac.id")
    to, subject, html, png = qr.sent[0]
    assert to == "13323018@mahasiswa.itb.ac.id" and subject == "QR login Orbit 10.00"
    assert "berlaku sampai 10.02" in html and "cid:orbitqr" in html
    state = qr.kiosk.state_dict()
    assert state["state"] == "qr_wait" and state["qr_email"] == to
    # The camera reads the emailed PNG itself.
    qr.camera.frame = cv2.imdecode(
        np.frombuffer(png, "uint8"), cv2.IMREAD_COLOR
    )
    assert qr.scan_once() == "session"
    state = qr.kiosk.state_dict()
    assert state["state"] == "session" and state["via"] == "qr"
    assert state["student"]["nim"] == "13323018"


def test_qr_is_single_use(qr):
    ask(qr)
    text = qr_text(qr.sent[0][3])
    assert qr.redeem(text) == "session"
    qr.kiosk.end()
    qr.kiosk._to_idle()
    qr.kiosk.qr_open()
    assert qr.redeem(text) == "rejected"  # not the awaited nonce
    # Even if the kiosk awaited it again, the row is used.
    qr.kiosk.qr_wait(text[len(PREFIX) :], "x", 120)
    assert qr.redeem(text) == "rejected"
    assert qr.kiosk.state_dict()["reason"] == "qr_rejected"


def test_qr_expires_after_two_minutes(qr):
    ask(qr)
    text = qr_text(qr.sent[0][3])
    qr._clock.now += timedelta(seconds=121)
    assert qr.redeem(text) == "rejected"
    assert qr.kiosk.state_dict()["state"] == "unknown_card"


def test_kiosk_wait_times_out(qr):
    ask(qr)
    qr.kiosk._clock.t += 121
    assert qr.kiosk.state_dict()["state"] == "idle"
    assert qr.kiosk.qr_pending() is None


def test_old_qr_is_refused_after_a_new_one(qr):
    ask(qr)
    old = qr_text(qr.sent[0][3])
    qr.kiosk.qr_cancel()
    ask(qr)
    assert qr.redeem(old) == "rejected"


def test_rate_limit_three_per_ten_minutes(qr):
    for _ in range(3):
        assert ask(qr)[0] == "sent"
        qr.kiosk.qr_cancel()
    assert ask(qr) == ("rate_limited", None)
    qr._clock.now += timedelta(minutes=10, seconds=1)
    assert qr.request("13323018")[0] == "sent"


def test_unknown_and_deleted_nim_are_not_registered(qr, database):
    assert ask(qr, "13399999") == ("not_registered", None)
    state = qr.kiosk.state_dict()
    assert state["state"] == "unknown_card" and state["reason"] == "not_registered"
    database.delete_student(int(database.get_student_by_nim("13323018")["student_id"]))
    qr.kiosk._to_idle()
    assert ask(qr) == ("not_registered", None)
    assert qr.sent == []


def test_invalid_nim_and_not_on_keypad(qr):
    assert ask(qr, "1234") == ("invalid", None)
    qr.kiosk.qr_cancel()
    assert qr.request("13323018") == ("busy", None)


def test_ktm_session_wins_over_a_pending_qr(qr, database):
    ask(qr)
    text = qr_text(qr.sent[0][3])
    other = database.create_student(
        {
            "name": "Budi",
            "nim": "13323019",
            "email": "b@example.com",
            "phone": "",
            "rfid_uid": None,
        }
    )
    assert qr.kiosk.start_session(other)
    assert qr.redeem(text) == "rejected"
    state = qr.kiosk.state_dict()
    assert state["state"] == "session" and state["student"]["nim"] == "13323019"
    assert state["via"] == "ktm"


def test_mail_failure_keeps_the_keypad(qr):
    def boom(*a):
        raise OSError("smtp down")

    qr.send_mail = boom
    assert ask(qr) == ("mail_failed", None)
    assert qr.kiosk.state_dict()["state"] == "qr_nim"


def test_other_qr_codes_are_ignored(qr):
    ask(qr)
    assert qr.redeem("https://example.com") == "ignored"
    assert qr.kiosk.state_dict()["state"] == "qr_wait"


def test_routes_kiosk_only(client, database, monkeypatch):
    database.create_student(
        {
            "name": "Rina",
            "nim": "13323018",
            "email": "x@example.com",
            "phone": "",
            "rfid_uid": None,
        }
    )
    sent = []
    monkeypatch.setattr(app_module.qr_login, "send_mail", lambda *a: sent.append(a))
    proxied = {"X-Forwarded-For": "100.64.0.2"}
    assert client.post("/api/kiosk/qr/open", headers=proxied).status_code == 403
    assert (
        client.post(
            "/api/kiosk/qr/request", json={"nim": "13323018"}, headers=proxied
        ).status_code
        == 403
    )
    assert client.post("/api/kiosk/qr/open").get_json()["success"]
    res = client.post("/api/kiosk/qr/request", json={"nim": "13323018"}).get_json()
    assert (
        res == {"success": True, "email": "13323018@mahasiswa.itb.ac.id"}
        and len(sent) == 1
    )
    assert client.get("/api/kiosk/state").get_json()["state"] == "qr_wait"
    assert client.post("/api/kiosk/qr/cancel").get_json()["success"]
    assert client.get("/api/kiosk/state").get_json()["state"] == "idle"
