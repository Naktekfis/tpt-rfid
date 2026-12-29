"""Orderings between the rack worker, station sessions and admin requests
(audit 2026-12-29: B-01, B-02, B-04, B-05, B-07, B-10, R-01, R-02, R-04, R-05)."""

import threading

import pytest
from sqlalchemy import event as sa_event
from sqlalchemy.exc import OperationalError

import app as app_module
from tests.conftest import admin_session
from tests.test_sqlite import _make_app
from tests.test_station import Clock, FakeReader, make_student, make_tool
from utils import AlarmEvent, Tool, Transaction, db
from utils.database_handler import DatabaseHandler
from utils.models import Student
from utils.presence import PresenceMonitor
from utils.presence_v2 import AdaptivePresence
from utils.station import Station
from utils.tool_presence import ToolPresenceService

EPC = "E2000017221101AA01000000"


class Rack:
    """Station + presence service as app.py wires them, on one test clock."""

    def __init__(self, app, database, background=False, confirm=0.5):
        self.clock = Clock()
        self.reader = FakeReader()
        self.database = database
        self.station = Station(app, database, clock=self.clock)
        self.service = ToolPresenceService(
            app,
            database,
            self.reader,
            PresenceMonitor(1.5, clock=self.clock),
            clock=self.clock,
            station=self.station,
            alarm_confirm_seconds=confirm,
            background=background,
            shadow=AdaptivePresence(1.5, 14.5, clock=self.clock),
            shadow_acts=True,
        )
        self.station.settle = self.service.settle
        self.station.departure_pending = self.service.departure_pending

    def run(self, seconds, *epcs):
        end = self.clock.t + seconds
        while self.clock.t < end:
            self.clock.t += 0.125
            try:
                self.service.on_round(list(epcs))
            except OperationalError:
                pass  # logged at the worker boundary (_work); rounds go on

    def finish(self):
        """Let the background worker handle everything, then end it."""
        self.release.set()
        self.service.stop()
        for thread in threading.enumerate():
            if thread.name == "tool-presence":
                thread.join(10)

    def unit(self, uid=EPC):
        db.session.expire_all()
        return Tool.query.filter_by(rfid_uid=uid).one()

    def loans(self):
        db.session.expire_all()
        return Transaction.query.filter_by(status="borrowed").all()


@pytest.fixture()
def rack(app, database):
    return Rack(app, database)


@pytest.fixture()
def alice(database):
    return make_student(database, 1)


@pytest.fixture()
def bob(database):
    return make_student(database, 2)


# ---- B-01: a take belongs to the session it was decided in ----


@pytest.fixture()
def held_rack(app, database):
    """The worker stops in front of the next "left" until `release` is set."""
    rack = Rack(app, database, background=True)
    rack.reached, rack.release = threading.Event(), threading.Event()
    process = rack.service._process

    def held(events, *args):
        if any(e.kind == "left" for e in events):
            rack.reached.set()
            assert rack.release.wait(10)
        process(events, *args)

    rack.service._process = held
    yield rack
    rack.finish()


def _take_during_session(rack, who):
    make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    assert rack.station.start_session(who)
    rack.run(1.625)
    assert rack.reached.wait(10)


@pytest.mark.parametrize("timeout", [False, True])
def test_take_decided_before_the_end_is_the_first_students(
    held_rack, alice, bob, timeout
):
    rack = held_rack
    _take_during_session(rack, alice)
    if timeout:
        rack.clock.t += 60
        assert rack.station.state_dict()["state"] == "summary"
    else:
        assert rack.station.end()
    results = []
    tap = threading.Thread(
        target=lambda: results.append(rack.station.on_card(bob["rfid_uid"]))
    )
    tap.start()
    tap.join(0.3)
    waited = tap.is_alive()
    rack.finish()
    tap.join(10)
    assert results == ["session"]
    assert [t.student_id for t in rack.loans()] == [int(alice["student_id"])]
    state = rack.station.state_dict()
    assert state["student"]["student_id"] == bob["student_id"]
    assert state["borrowed"] == [] and rack.reader.beeps == 0
    assert waited  # the summary of A was complete before B's session opened
    assert len(rack.station._closed[-1]["borrowed"]) == 1


def test_late_take_shows_up_in_the_summary(held_rack, alice):
    rack = held_rack
    _take_during_session(rack, alice)
    rack.station.end()
    rack.clock.t += 2
    rack.release.set()
    assert rack.service.settle(10)
    state = rack.station.state_dict()
    assert state["state"] == "summary" and len(state["borrowed"]) == 1
    assert state["summary_ends_in"] == 3.0  # time to read the late line


def test_cancel_with_an_undecided_take_is_a_conflict(held_rack, alice, monkeypatch):
    rack = held_rack
    monkeypatch.setattr("utils.tool_presence.SETTLE_SECONDS", 0.05)
    _take_during_session(rack, alice)
    assert rack.station.cancel() == "conflict"


def test_take_without_a_session_is_still_borrowed_by_a_late_tap(rack, alice):
    make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    rack.run(1.625)  # left decided, alarm not confirmed yet
    rack.station.start_session(alice)
    rack.run(1)
    assert len(rack.loans()) == 1 and rack.reader.beeps == 0


# ---- B-02: return and late identification of one unit ----


def _alarm(rack):
    make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    rack.run(3)
    assert rack.reader.beeps == 1 and len(rack.service.open_alarms()) == 1


def _assert_back_on_the_rack(rack):
    unit = rack.unit()
    assert (unit.status, unit.presence) == ("available", "present")
    assert rack.loans() == [] and rack.service.open_alarms() == []
    assert rack.station.state_dict()["borrowed"] == []


def test_tap_between_the_read_and_the_return(rack, alice, monkeypatch):
    _alarm(rack)
    real, done = rack.database.get_tool_presence_info, []

    def info_then_tap(epc):
        info = real(epc)
        if not done:
            done.append(rack.station.start_session(alice))
        return info

    monkeypatch.setattr(rack.database, "get_tool_presence_info", info_then_tap)
    rack.run(3, EPC)
    assert done == [True]
    _assert_back_on_the_rack(rack)


def test_return_between_the_alarm_list_and_the_loan(rack, alice, monkeypatch):
    _alarm(rack)
    real, done = rack.database.borrow_tool_atomic, []

    def return_then_borrow(*args, **kwargs):
        if not done:
            done.append(1)
            rack.run(0.125, EPC)
        return real(*args, **kwargs)

    monkeypatch.setattr(rack.database, "borrow_tool_atomic", return_then_borrow)
    assert rack.station.start_session(alice) and done
    rack.run(3, EPC)
    _assert_back_on_the_rack(rack)
    assert Transaction.query.count() == 0


# ---- B-04: borrow against delete, on two SQLite connections ----


@pytest.fixture()
def file_db(tmp_path):
    flask_app = _make_app(tmp_path / "race.db")
    handler = DatabaseHandler(flask_app)
    with flask_app.app_context():
        person = Student(
            name="A", nim="11111111", email="a@x.com", phone="081", rfid_uid="S1"
        )
        tool = Tool(name="T", rfid_uid=EPC, category="x")
        db.session.add_all([person, tool])
        db.session.commit()
        ids = person.id, tool.id
    yield flask_app, handler, ids[0], ids[1]
    with flask_app.app_context():
        db.engine.dispose()


def _before_first_tool_update(flask_app, action):
    """Run `action` on its own connection right before the first UPDATE tools."""
    results = []

    def run():
        with flask_app.app_context():
            try:
                results.append(action())
            except ValueError as exc:
                results.append(exc)

    def hook(conn, cursor, statement, *args):
        if statement.startswith("UPDATE tools") and not results:
            results.append("running")
            thread = threading.Thread(target=run)
            thread.start()
            thread.join(20)

    sa_event.listen(db.engine, "before_cursor_execute", hook)
    return results


def test_borrow_wins_over_delete(file_db):
    flask_app, handler, student_id, tool_id = file_db
    with flask_app.app_context():
        other = _before_first_tool_update(
            flask_app, lambda: handler.borrow_tool_atomic(student_id, tool_id)
        )
        assert handler.delete_tool_unit(tool_id) == "active"
        assert other[1]["status"] == "borrowed"
        assert handler.get_tool_presence_info(EPC)["id"] == tool_id
        assert handler.close_borrow(tool_id)["status"] == "returned"


def test_delete_wins_over_borrow(file_db):
    flask_app, handler, student_id, tool_id = file_db
    with flask_app.app_context():
        other = _before_first_tool_update(
            flask_app, lambda: handler.delete_tool_unit(tool_id)
        )
        with pytest.raises(ValueError):
            handler.borrow_tool_atomic(student_id, tool_id)
        assert other[1] == "ok"
        assert Transaction.query.count() == 0


# ---- B-05: one failed write must not cost the alarm ----


def _fail_once(monkeypatch, database, name, matches=lambda args: True):
    real, failed = getattr(database, name), []

    def flaky(*args, **kwargs):
        if not failed and matches(args):
            failed.append(1)
            raise OperationalError(name, {}, Exception("database is locked"))
        return real(*args, **kwargs)

    monkeypatch.setattr(database, name, flaky)
    return failed


WRITES = {
    "set_tool_presence": lambda args: args[1] == "missing",
    "create_alarm": lambda args: True,
}


@pytest.mark.parametrize("write", sorted(WRITES))
def test_alarm_survives_one_locked_write(rack, monkeypatch, write):
    make_tool(rack.database, EPC)
    failed = _fail_once(monkeypatch, rack.database, write, WRITES[write])
    rack.service.on_round([EPC])
    rack.run(30)
    assert failed and rack.reader.beeps == 1
    assert AlarmEvent.query.count() == 1 and rack.unit().presence == "missing"


@pytest.mark.parametrize("write", sorted(WRITES))
def test_return_cancels_the_alarm_retry(rack, monkeypatch, write):
    make_tool(rack.database, EPC)
    failed = _fail_once(monkeypatch, rack.database, write, WRITES[write])
    rack.service.on_round([EPC])
    while not failed:
        rack.run(0.125)
    rack.run(30, EPC)
    assert rack.reader.beeps == 0 and AlarmEvent.query.count() == 0
    assert rack.unit().presence == "present" and rack.service._pending == {}


# ---- B-07: deleting the borrower of the running session ----


def test_delete_of_the_session_owner_is_refused(client, database, student, tool):
    admin_session(client)
    station = app_module.station
    url = f"/api/admin/students/{student['student_id']}/delete"
    assert station.start_session(student)
    res = client.post(url)
    assert res.status_code == 409 and "station" in res.get_json()["error"]
    assert station.on_tool_left({"id": int(tool["tool_id"]), "status": "available"})
    assert Transaction.query.one().student_id == int(student["student_id"])
    database.close_borrow(int(tool["tool_id"]))
    station.end()
    assert client.post(url).status_code == 200


def test_take_in_a_session_of_a_deleted_account_alarms(rack, alice):
    make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    rack.station.start_session(alice)
    assert rack.database.delete_student(int(alice["student_id"])) == "ok"
    rack.run(3)
    assert rack.reader.beeps == 1 and len(rack.service.open_alarms()) == 1
    assert rack.loans() == [] and rack.station.state_dict()["state"] == "idle"


# ---- B-10: a freed tag registered again ----


def _reregister(rack, old):
    database = rack.database
    assert database.delete_tool_unit(int(old["tool_id"])) == "ok"
    kind = database.create_tool_type("Bor")
    new = database.create_tool_unit(int(kind["type_id"]), 1, EPC)
    rack.service.tool_registered(EPC, int(new["tool_id"]))
    return new


@pytest.mark.parametrize("away", [30, 1.625])  # alarmed | alarm not confirmed yet
def test_reregistered_absent_tag_is_not_present_until_read(rack, away):
    old = make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    rack.run(away)
    beeps = rack.reader.beeps
    _reregister(rack, old)
    rack.run(30)
    assert rack.unit().presence != "present"
    assert rack.reader.beeps == beeps and rack.service.open_alarms() == []
    rack.run(1, EPC)
    assert rack.unit().presence == "present"


def test_reregistered_tag_still_on_the_rack_is_present_at_once(rack):
    old = make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    _reregister(rack, old)
    assert rack.unit().presence == "present"


# ---- a return that fails twice is tried again ----


def _fail(monkeypatch, database, name, times):
    real, failed = getattr(database, name), []

    def flaky(*args, **kwargs):
        if len(failed) < times:
            failed.append(1)
            raise OperationalError(name, {}, Exception("database is locked"))
        return real(*args, **kwargs)

    monkeypatch.setattr(database, name, flaky)
    return failed


def _borrowed_and_gone(rack, alice):
    make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    rack.station.start_session(alice)
    rack.run(3)
    rack.station.end()
    assert len(rack.loans()) == 1 and rack.unit().presence == "missing"


@pytest.mark.parametrize("write", ["close_borrow", "get_tool_presence_info"])
def test_return_survives_two_locked_attempts(rack, alice, monkeypatch, write):
    _borrowed_and_gone(rack, alice)
    failed = _fail(monkeypatch, rack.database, write, 2)
    rack.run(5, EPC)
    assert len(failed) == 2 and rack.loans() == []
    assert rack.unit().presence == "present" and rack.unit().status == "available"


def test_return_still_waiting_is_stored_before_the_next_take(rack, alice, monkeypatch):
    _borrowed_and_gone(rack, alice)
    monkeypatch.setattr("utils.tool_presence.ALARM_RETRY_SECONDS", 3600)
    failed = _fail(monkeypatch, rack.database, "close_borrow", 2)
    rack.run(0.5, EPC)
    assert len(failed) == 2 and len(rack.loans()) == 1
    rack.run(10)  # taken again, no session: the old loan ends and it alarms
    assert rack.loans() == [] and rack.reader.beeps == 1
    assert rack.unit().presence == "missing"


def test_departure_waits_while_the_return_cannot_be_stored(rack, alice, monkeypatch):
    _borrowed_and_gone(rack, alice)
    failed = _fail(monkeypatch, rack.database, "close_borrow", 8)
    rack.run(0.5, EPC)
    rack.run(30)
    assert len(failed) == 8 and rack.loans() == [] and rack.reader.beeps == 1
    assert rack.unit().presence == "missing"


# ---- R-01: "Bukan saya" while a take still waits for its retry ----


def test_cancel_with_a_take_waiting_for_its_retry(rack, alice, bob, monkeypatch):
    make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    assert rack.station.start_session(alice)
    failed = _fail(monkeypatch, rack.database, "get_tool_presence_info", 2)
    while len(failed) < 2:
        rack.run(0.125)
    assert rack.station.cancel() == "conflict"
    assert rack.station.end()
    assert rack.station.on_card(bob["rfid_uid"]) == "session"
    rack.run(30)
    assert [t.student_id for t in rack.loans()] == [int(alice["student_id"])]
    assert rack.station.state_dict()["borrowed"] == []


# ---- R-02: a locked database is not "nobody is logged in" ----


@pytest.mark.parametrize("confirm", [0.5, 0])
def test_take_in_a_session_survives_two_locked_borrows(
    app, database, alice, monkeypatch, confirm
):
    rack = Rack(app, database, confirm=confirm)
    make_tool(database, EPC)
    rack.service.on_round([EPC])
    assert rack.station.start_session(alice)
    failed = _fail(monkeypatch, database, "borrow_tool_atomic", 2)
    rack.run(30)
    assert len(failed) == 2
    assert [t.student_id for t in rack.loans()] == [int(alice["student_id"])]
    assert rack.reader.beeps == 0 and AlarmEvent.query.count() == 0
    assert rack.unit().presence == "missing"


# ---- R-04: a "left" decided for the old unit, handled after the new one ----


@pytest.mark.parametrize("session", [False, True])
def test_queued_left_of_the_old_unit_is_not_the_new_units(held_rack, alice, session):
    rack = held_rack
    old = make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    assert rack.service.settle(10)
    rack.run(1.625)
    assert rack.reached.wait(10)
    _reregister(rack, old)
    assert rack.unit().presence != "present"
    rack.release.set()
    assert rack.service.settle(10)
    if session:
        assert rack.station.start_session(alice)
    rack.run(30)
    rack.finish()
    assert rack.unit().presence != "present"
    assert rack.reader.beeps == 0 and AlarmEvent.query.count() == 0
    assert Transaction.query.count() == 0


def test_new_unit_on_an_old_tag_still_alarms(rack):
    old = make_tool(rack.database, EPC)
    rack.service.on_round([EPC])
    _reregister(rack, old)
    rack.run(30)
    assert rack.reader.beeps == 1 and rack.unit().presence == "missing"


# ---- R-05: unit deleted (or borrowed) right before its alarm is stored ----


def test_no_alarm_for_a_unit_deleted_meanwhile(rack, monkeypatch):
    tool = make_tool(rack.database, EPC)
    real, done = rack.database.create_alarm, []

    def delete_then_create(tool_id):
        done.append(rack.database.delete_tool_unit(int(tool["tool_id"])))
        return real(tool_id)

    monkeypatch.setattr(rack.database, "create_alarm", delete_then_create)
    rack.service.on_round([EPC])
    rack.run(30)
    assert done == ["ok"]
    assert AlarmEvent.query.count() == 0 and rack.database.get_open_markers() == []
    assert rack.reader.beeps == 0
