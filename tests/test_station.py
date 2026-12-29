from datetime import datetime, timedelta

import pytest

import app as app_module
from tests.conftest import TEST_PIN, admin_session
from utils import AlarmEvent, Tool, Transaction, db
from utils.station import Station
from utils.presence import PresenceMonitor
from utils.tool_presence import ToolPresenceService


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class FakeReader:
    def __init__(self):
        self.beeps = 0

    def add_round_listener(self, cb):
        pass

    def beep(self, *a):
        self.beeps += 1


def make_student(database, n):
    return database.create_student(
        {
            "name": f"S{n}",
            "nim": f"2000000{n}",
            "email": f"s{n}@example.com",
            "phone": "0800000000",
            "rfid_uid": f"0102030{n}",
            "nfc_uid": f"0102030{n}",
        }
    )


def make_tool(database, uid, status="available"):
    return database.create_tool(
        {"name": uid, "rfid_uid": uid, "category": "x", "status": status}
    )


@pytest.fixture()
def clock():
    return Clock()


@pytest.fixture()
def station(app, database, clock):
    return Station(app, database, clock=clock)


@pytest.fixture()
def env(app, database, station, clock):
    reader = FakeReader()
    service = ToolPresenceService(
        app,
        database,
        reader,
        PresenceMonitor(5.0, clock=clock),
        True,
        clock=clock,
        station=station,
    )
    return service, reader


@pytest.fixture()
def alice(database):
    return make_student(database, 1)


@pytest.fixture()
def bob(database):
    return make_student(database, 2)


def start_session(station, clock, who):
    assert station.on_card(who["rfid_uid"]) == "session"
    assert station.state_dict()["state"] == "session"


def leave_and_return_setup(service, clock, uid, status="available"):
    t = make_tool(service.database, uid, status)
    service.on_round([uid])
    clock.t += 6
    return t


def tool_left(service, clock, uids_present=()):
    clock.t += 6
    service.on_round(list(uids_present))


def tool_back(service, clock, uid):
    clock.t += 1
    service.on_round([uid])
    service.on_round([uid])  # back needs two reads within 1 s


# ---- NFC identity ----


def test_registered_card_starts_session(station, alice):
    assert station.state_dict()["state"] == "idle"
    assert station.on_card(alice["rfid_uid"]) == "session"
    state = station.state_dict()
    assert state["student"]["student_id"] == alice["student_id"]
    assert state["expires_in"] == 60.0
    assert state["can_cancel"] is True


def test_unknown_card_then_idle(station, clock):
    assert station.on_card("DEADBEEF") == "unknown_card"
    state = station.state_dict()
    assert state["state"] == "unknown_card"
    assert state["student"] is None
    assert state["unknown_ends_in"] == 4.0
    clock.t += 3
    assert station.state_dict()["state"] == "unknown_card"
    clock.t += 1
    assert station.state_dict()["state"] == "idle"


def test_known_card_can_follow_unknown_card(station, alice):
    station.on_card("DEADBEEF")
    assert station.on_card(alice["rfid_uid"]) == "session"


def test_cards_never_replace_or_extend_active_session(station, clock, alice, bob):
    station.on_card(alice["rfid_uid"])
    clock.t += 10
    for uid in (alice["rfid_uid"], bob["rfid_uid"], "DEADBEEF"):
        assert station.on_card(uid) == "busy"
        state = station.state_dict()
        assert state["student"]["student_id"] == alice["student_id"]
        assert state["expires_in"] == 50.0
    assert station.start_session(bob) is False


def test_card_can_start_session_after_summary(station, alice, bob):
    station.on_card(alice["rfid_uid"])
    station.end()
    assert station.on_card(bob["rfid_uid"]) == "session"
    assert station.state_dict()["student"]["student_id"] == bob["student_id"]


# ---- session: tool events ----


def test_session_borrow_on_left(env, station, clock, alice, database):
    service, reader = env
    t = leave_and_return_setup(service, clock, "T1")
    start_session(station, clock, alice)
    tool_left(service, clock)
    row = db.session.get(Tool, int(t["tool_id"]))
    assert row.status == "borrowed" and row.presence == "missing"
    assert service.open_alarms() == [] and reader.beeps == 0
    txn = Transaction.query.one()
    assert txn.student_id == int(alice["student_id"])
    assert txn.due_at - txn.borrow_time == timedelta(days=1)
    st = station.state_dict()
    assert [b["tool_id"] for b in st["borrowed"]] == [t["tool_id"]]
    assert st["can_cancel"] is False


def test_rack_read_closes_any_loan_in_a_session(
    env, station, clock, alice, bob, database
):
    """Borrow-only station: a tool back on the rack closes its loan, whoever
    is logged in; the session neither records nor extends on it."""
    service, _ = env
    mine = make_tool(database, "T1")
    theirs = make_tool(database, "T2")
    service.on_round(["T1", "T2"])
    database.borrow_tool_atomic(alice["student_id"], mine["tool_id"])
    database.borrow_tool_atomic(bob["student_id"], theirs["tool_id"])
    clock.t += 6
    service.on_round([])  # both leave: borrowed, no alarm
    start_session(station, clock, alice)
    tool_back(service, clock, "T1")
    tool_back(service, clock, "T2")
    rows = {t.tool_name: t for t in Transaction.query.all()}
    assert rows["T1"].status == "returned" and rows["T1"].returned_by_id == int(
        alice["student_id"]
    )
    assert rows["T2"].status == "returned" and rows["T2"].returned_by_id == int(
        bob["student_id"]
    )
    assert Tool.query.filter_by(status="available").count() == 2
    st = station.state_dict()
    assert "returned" not in st and st["can_cancel"] is True


def test_extension_and_cap(env, station, clock, alice, database):
    service, _ = env
    for uid in ("T1", "T2", "T3", "T4"):
        make_tool(database, uid)
    service.on_round(["T1", "T2", "T3", "T4"])
    clock.t += 6
    start_session(station, clock, alice)
    left0 = station.state_dict()["expires_in"]
    service.on_round(["T2", "T3", "T4"])  # T1 left at once (monotonic clock unchanged)
    assert station.state_dict()["expires_in"] == pytest.approx(left0 + 30, abs=0.2)
    # events in quick succession: capped at 120 s from now
    clock.t += 6
    service.on_round(["T3", "T4"])
    clock.t += 6
    service.on_round(["T4"])
    clock.t += 6
    service.on_round([])
    assert station.state_dict()["expires_in"] <= 120.0


def test_timeout_summary_idle(env, station, clock, alice):
    service, _ = env
    start_session(station, clock, alice)
    clock.t += 61
    st = station.state_dict()
    assert st["state"] == "summary" and st["borrowed"] == []
    clock.t += 2
    assert station.state_dict()["state"] == "summary"
    clock.t += 1
    assert station.state_dict()["state"] == "idle"


def test_end_goes_to_summary(station, clock, alice):
    assert station.end() is False
    start_session(station, clock, alice)
    assert station.end() is True
    assert station.state_dict()["state"] == "summary"
    clock.t += 2.9
    assert station.state_dict()["state"] == "summary"
    clock.t += 0.1
    assert station.state_dict()["state"] == "idle"


def test_cancel_before_and_after_tool_events(env, station, clock, alice, database):
    service, _ = env
    assert station.cancel() == "no_session"
    make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t += 6
    start_session(station, clock, alice)
    assert station.state_dict()["can_cancel"] is True
    assert station.cancel() == "ok"
    assert station.state_dict()["state"] == "idle"
    start_session(station, clock, alice)
    service.on_round([])
    assert station.cancel() == "conflict"
    assert station.state_dict()["state"] == "session"


# ---- no session ----


def test_no_session_left_raises_alarm(env, station, clock, database):
    service, reader = env
    leave_and_return_setup(service, clock, "T1")
    tool_left(service, clock)
    assert len(service.open_alarms()) == 1 and reader.beeps == 1


def test_no_session_back_of_borrowed_closes_the_loan(env, clock, alice, database):
    service, reader = env
    t = make_tool(database, "T1")
    service.on_round(["T1"])
    database.borrow_tool_atomic(alice["student_id"], t["tool_id"])
    clock.t += 6
    service.on_round([])
    tool_back(service, clock, "T1")
    txn = Transaction.query.one()
    assert txn.status == "returned" and txn.return_verified is True
    assert txn.returned_by_id == int(alice["student_id"])
    assert db.session.get(Tool, int(t["tool_id"])).status == "available"
    assert service.open_alarms() == [] and reader.beeps == 0


# ---- alarm grace ----


def test_grace_conversion(env, station, clock, alice, database):
    service, reader = env
    fresh = make_tool(database, "T1")
    old = make_tool(database, "T2")
    service.on_round(["T1", "T2"])
    clock.t += 6
    service.on_round([])
    assert len(service.open_alarms()) == 2
    old_alarm = AlarmEvent.query.filter_by(tool_id=int(old["tool_id"])).one()
    old_alarm.started_at = datetime.utcnow() - timedelta(seconds=90)
    fresh_alarm = AlarmEvent.query.filter_by(tool_id=int(fresh["tool_id"])).one()
    fresh_alarm.started_at = datetime.utcnow() - timedelta(seconds=40)
    db.session.commit()
    start_session(station, clock, alice)
    f = db.session.get(Tool, int(fresh["tool_id"]))
    o = db.session.get(Tool, int(old["tool_id"]))
    assert f.status == "borrowed" and o.status == "available"
    db.session.refresh(fresh_alarm)
    assert fresh_alarm.ended_by == "late_identify"
    assert fresh_alarm.student_id == int(alice["student_id"])
    open_ = service.open_alarms()
    assert [a["tool_id"] for a in open_] == [old["tool_id"]]
    assert Transaction.query.one().student_id == int(alice["student_id"])
    st = station.state_dict()
    assert st["borrowed"][0]["late_identify"] is True and st["can_cancel"] is False


# ---- overdue ----


def test_overdue_from_due_at(database, alice):
    t = make_tool(database, "T1")
    database.borrow_tool_atomic(alice["student_id"], t["tool_id"])
    txn = Transaction.query.one()
    assert txn.to_dict()["is_overdue"] is False
    txn.due_at = datetime.utcnow() - timedelta(minutes=1)
    db.session.commit()
    assert txn.to_dict()["is_overdue"] is True
    # old row without due_at: borrow_time + LOAN_DAYS
    txn.due_at = None
    txn.borrow_time = datetime.utcnow() - timedelta(days=1, hours=1)
    db.session.commit()
    d = txn.to_dict()
    assert d["is_overdue"] is True and d["due_at"] is not None
    txn.borrow_time = datetime.utcnow() - timedelta(hours=12)
    db.session.commit()
    assert txn.to_dict()["is_overdue"] is False
    board = database.get_board()
    assert board[0]["units"][0]["is_overdue"] is False


# ---- routes ----


@pytest.fixture()
def app_station(app, clock, monkeypatch):
    monkeypatch.setattr(app_module.station, "_clock", clock)
    app_module.station._reset_all()
    yield app_module.station
    app_module.station._reset_all()


def test_state_shape(client, app_station, database):
    make_tool(database, "T1")
    data = client.get("/api/station/state").get_json()
    assert data["success"] is True and data["state"] == "idle"
    assert set(data) >= {"board", "alarms", "student", "reason"}
    assert "unverified_returns" not in data
    unit = data["board"][0]["units"][0]
    assert set(unit) >= {
        "tool_id",
        "unit_no",
        "presence",
        "status",
        "borrower_name",
        "borrower_nim",
        "due_at",
        "is_overdue",
    }
    assert data["board"][0]["type_name"]


def test_debug_identify_end_cancel(client, app_station, alice):
    assert client.get("/debug/station/identify?student_id=999").status_code == 404
    res = client.get(f"/debug/station/identify?student_id={alice['student_id']}")
    assert res.get_json()["success"] is True
    assert (
        client.get(
            f"/debug/station/identify?student_id={alice['student_id']}"
        ).status_code
        == 409
    )
    data = client.get("/api/station/state").get_json()
    assert data["state"] == "session" and data["student"]["name"] == "S1"
    assert "photo_data" not in data["student"]
    assert client.post("/api/station/end").status_code == 200
    assert client.get("/api/station/state").get_json()["state"] == "summary"
    assert client.post("/api/station/end").status_code == 409
    client.get(f"/debug/station/identify?student_id={alice['student_id']}")
    assert client.post("/api/station/cancel").status_code == 200
    assert client.post("/api/station/cancel").status_code == 409


def test_cancel_conflict_after_tool_event(client, app_station, alice, database):
    app_station.start_session(alice)
    t = make_tool(database, "T1")
    assert app_station.on_tool_left({"id": int(t["tool_id"]), "status": "available"})
    assert client.post("/api/station/cancel").status_code == 409


def test_markers_are_admin_only_and_passive(client, database):
    """An open alarm is the "Diambil tanpa izin" marker; there is no ack."""
    t = make_tool(database, "T1")
    database.create_alarm(int(t["tool_id"]))
    url = "/api/admin/markers"
    assert client.get(url, headers={"Accept": "application/json"}).status_code == 401
    assert client.post("/api/admin/login", json={"pin": TEST_PIN}).status_code == 200
    markers = client.get(url).get_json()["markers"]
    assert len(markers) == 1
    m = markers[0]
    assert set(m) == {"tool_id", "tag", "name", "since", "clip_url"}
    assert m["tool_id"] == t["tool_id"] and m["tag"] == "T1" and m["clip_url"] is None
    assert client.post("/api/alarms/1/ack").status_code != 200  # no ack route
    database.close_alarms_for_tool(int(t["tool_id"]), "returned")
    assert client.get(url).get_json()["markers"] == []


def test_unit_history_merges_loans_and_markers(client, app_station, alice, database):
    """Unit sheet on Alat: newest first, loans and "Diambil tanpa izin" together."""
    t = make_tool(database, "T1")
    database.create_alarm(int(t["tool_id"]))
    database.close_alarms_for_tool(int(t["tool_id"]), "returned")
    app_station.start_session(alice)
    assert app_station.on_tool_left({"id": int(t["tool_id"]), "status": "available"})
    url = "/api/admin/tool_units/%s/history" % t["tool_id"]
    assert client.get(url, headers={"Accept": "application/json"}).status_code == 401
    assert client.post("/api/admin/login", json={"pin": TEST_PIN}).status_code == 200
    history = client.get(url).get_json()["history"]
    assert [e["kind"] for e in history] == ["loan", "taken"]
    assert history[0]["student_name"] and history[0]["ended_at"] is None
    assert history[1]["ended_at"]
    storage = client.get("/api/admin/security").get_json()["storage"]
    assert storage["used"] >= 0 and storage["limit"] > 0


def test_state_keeps_borrowers_from_other_clients(client, app_station, alice, database):
    t = make_tool(database, "T1")
    app_station.start_session(alice)
    assert app_station.on_tool_left({"id": int(t["tool_id"]), "status": "available"})

    local = client.get("/api/station/state").get_json()
    assert set(local["student"]) == {"name", "nim"}
    assert local["board"][0]["units"][0]["borrower_name"] == "S1"

    remote = {"REMOTE_ADDR": "10.42.0.1"}
    res = client.get("/api/station/state", environ_base=remote)
    data = res.get_json()
    assert data["state"] == "session" and data["student"] is None
    assert "borrowed" not in data
    unit = data["board"][0]["units"][0]
    assert unit["borrower_name"] is None and unit["borrower_nim"] is None
    assert alice["nim"] not in res.get_data(as_text=True)

    admin_session(client)
    data = client.get("/api/station/state", environ_base=remote).get_json()
    assert data["student"]["name"] == "S1"
    assert data["board"][0]["units"][0]["borrower_nim"] == alice["nim"]


def test_exit_desktop_only_from_station_screen(client, monkeypatch):
    import routes.station_routes as kr

    calls = []
    monkeypatch.setattr(kr.subprocess, "Popen", lambda args: calls.append(args))
    remote = client.post(
        "/api/station/exit-desktop", environ_base={"REMOTE_ADDR": "10.42.0.1"}
    )
    assert remote.status_code == 403 and calls == []
    assert client.post("/api/station/exit-desktop").status_code == 200
    assert calls == [["pkill", "-f", "chromium.*--kiosk"]]


# ---- returns in and after a session ----


def test_session_borrow_refused_raises_no_alarm(env, station, clock, alice, database):
    service, reader = env
    t = make_tool(database, "T1")
    service.on_round(["T1"])
    db.session.add(
        Transaction(
            student_id=int(alice["student_id"]),
            student_name="S1",
            tool_id=int(t["tool_id"]),
            tool_name="T1",
            status="borrowed",
        )
    )
    db.session.commit()  # stale open borrow: borrow_tool_atomic refuses
    start_session(station, clock, alice)
    tool_left(service, clock)
    assert service.open_alarms() == [] and reader.beeps == 0


def test_put_back_while_choosing_returns_at_once(env, station, clock, alice, database):
    service, reader = env
    t = make_tool(database, "T1")
    service.on_round(["T1"])
    start_session(station, clock, alice)
    tool_left(service, clock)  # borrowed
    assert len(station.state_dict()["borrowed"]) == 1
    tool_back(service, clock, "T1")  # put back while choosing: returned at once
    txn = Transaction.query.one()
    assert txn.status == "returned" and txn.returned_by_id == int(alice["student_id"])
    assert db.session.get(Tool, int(t["tool_id"])).status == "available"
    assert station.state_dict()["borrowed"] == []
    tool_left(service, clock)  # taken again in the session: a new borrow
    assert Transaction.query.filter_by(status="borrowed").count() == 1
    assert len(station.state_dict()["borrowed"]) == 1
    assert service.open_alarms() == [] and reader.beeps == 0


def test_put_back_after_session_is_returned_by_borrower(
    env, station, clock, alice, database
):
    service, reader = env
    t = make_tool(database, "T1")
    service.on_round(["T1"])
    start_session(station, clock, alice)
    tool_left(service, clock)
    station.end()
    clock.t += 5
    station.tick()
    tool_back(service, clock, "T1")  # no 30 s wait any more
    txn = Transaction.query.one()
    assert txn.status == "returned" and txn.return_verified is True
    assert txn.returned_by_id == int(alice["student_id"])
    assert db.session.get(Tool, int(t["tool_id"])).status == "available"
    assert service.open_alarms() == [] and reader.beeps == 0


def test_stolen_tool_back_closes_alarm_at_once(env, clock, database):
    service, _ = env
    leave_and_return_setup(service, clock, "T1")
    tool_left(service, clock)
    assert len(service.open_alarms()) == 1
    tool_back(service, clock, "T1")
    assert service.open_alarms() == []
