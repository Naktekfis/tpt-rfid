import os
import pytest

import app as app_module
from utils import Tool, Transaction, db
from utils.presence import PresenceMonitor
from utils.tool_presence import ToolPresenceService


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class FakeReader:
    def __init__(self):
        self.listeners = []
        self.beeps = 0

    def add_round_listener(self, cb):
        self.listeners.append(cb)

    def beep(self, *a):
        self.beeps += 1


@pytest.fixture()
def env(app, database):
    clock = Clock()
    reader = FakeReader()
    service = ToolPresenceService(
        app, database, reader, PresenceMonitor(5.0, clock=clock), True, clock=clock
    )
    return service, reader, clock


def make_tool(database, uid, status="available"):
    return database.create_tool(
        {"name": uid, "rfid_uid": uid, "category": "x", "status": status}
    )


def test_unborrowed_tool_leaving_raises_alarm_and_beep(env, database):
    service, reader, clock = env
    t = make_tool(database, "T1")
    service.on_round(["T1"])
    assert db.session.get(Tool, int(t["tool_id"])).presence == "present"
    clock.t = 6
    service.on_round([])
    assert db.session.get(Tool, int(t["tool_id"])).presence == "missing"
    alarms = service.open_alarms()
    assert len(alarms) == 1 and alarms[0]["tool_id"] == t["tool_id"]
    assert reader.beeps == 1
    clock.t = 8
    service.on_round([])
    assert reader.beeps == 1 and len(service.open_alarms()) == 1
    diagnostics = service.diagnostics()
    assert diagnostics["missing_events_total"] == 1
    assert diagnostics["alarm_beeps_enqueued_total"] == 1
    assert diagnostics["timings"]["missing_to_beep_enqueue"]["samples"] == 1
    assert "T1" not in str(diagnostics)


def test_back_closes_alarm(env, database):
    service, _, clock = env
    make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t = 6
    service.on_round([])
    clock.t = 7
    service.on_round(["T1"])
    assert len(service.open_alarms()) == 1  # one read is not a return yet
    service.on_round(["T1"])
    assert service.open_alarms() == []
    assert Tool.query.filter_by(rfid_uid="T1").one().presence == "present"


def test_evidence_callback_receives_alarm_and_failure_preserves_beep(env, database):
    service, reader, clock = env
    tool = make_tool(database, "EVIDENCE-T1")
    captured = []

    def failed_capture(alarm):
        captured.append(alarm)
        raise OSError("synthetic storage failure")

    service.alarm_observer = failed_capture
    service.on_round(["EVIDENCE-T1"])
    clock.t = 6
    service.on_round([])
    assert captured[0]["tool_id"] == tool["tool_id"]
    assert len(service.open_alarms()) == 1
    assert reader.beeps == 1


def test_borrowed_tool_leaving_is_no_alarm(env, database):
    service, reader, clock = env
    make_tool(database, "T1", status="borrowed")
    service.on_round(["T1"])
    clock.t = 6
    service.on_round([])
    assert service.open_alarms() == []
    assert reader.beeps == 0
    assert Tool.query.filter_by(rfid_uid="T1").one().presence == "missing"


def test_unknown_epcs_tracked_until_gone(env):
    service, _, clock = env
    service.on_round(["X1"])
    assert service.unknown_epcs() == ["X1"]
    clock.t = 6
    service.on_round([])
    assert service.unknown_epcs() == []


def test_marker_closes_only_on_rack_read(env, database):
    """No admin ack: the "Diambil tanpa izin" marker ends when the tool is back."""
    service, _, clock = env
    make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t = 6
    service.on_round([])
    assert len(service.open_alarms()) == 1
    assert not hasattr(service, "acknowledge")
    service.on_round(["T1"])
    service.on_round(["T1"])  # back = two reads
    assert service.open_alarms() == []


def test_last_seen_write_is_throttled(env, database, monkeypatch):
    service, _, clock = env
    make_tool(database, "T1")
    writes = []
    orig = database.set_tool_presence
    monkeypatch.setattr(
        database, "set_tool_presence", lambda *a, **k: (writes.append(a), orig(*a, **k))
    )
    service.on_round(["T1"])
    for t in (1, 2, 5, 9):
        clock.t = t
        service.on_round(["T1"])
    assert len(writes) == 0  # the first read is written by close_borrow
    clock.t = 11
    service.on_round(["T1"])
    assert len(writes) == 1


def test_presence_api(client, database):
    make_tool(database, "T9")
    data = client.get("/api/presence").get_json()
    assert data["success"] is True
    assert data["tools"][0]["presence"] == "unknown"
    assert data["alarms"] == [] and "unknown_epcs" in data


def test_ack_route_is_gone(client, database):
    tool = make_tool(database, "T9")
    alarm = database.create_alarm(int(tool["tool_id"]))
    with client.session_transaction() as sess:
        sess["admin_logged_in"] = True
    assert client.post(f"/api/alarms/{alarm['alarm_id']}/ack").status_code != 200
    assert len(database.get_open_alarms()) == 1


def test_borrow_sets_due_at_one_day(database, student, tool):
    result = database.borrow_tool_atomic(student["student_id"], tool["tool_id"])
    assert result["due_at"] is not None
    delta = result["due_at"] - result["borrow_time"]
    assert delta.days == 1


def test_student_without_card(database):
    s = database.create_student(
        {"name": "A", "nim": "1", "email": "a@b.c", "phone": "0"}
    )
    assert s["rfid_uid"] is None
    assert app_module.database is database


def test_borrowed_tool_seen_at_boot_is_returned(env, database, student):
    service, _, _ = env
    t = make_tool(database, "T1")
    database.borrow_tool_atomic(student["student_id"], t["tool_id"])
    service.on_round(["T1"])  # first sighting since start ("new")
    assert Tool.query.filter_by(rfid_uid="T1").one().status == "available"
    txn = Transaction.query.one()
    assert txn.status == "returned" and txn.returned_by_id == int(student["student_id"])


@pytest.fixture()
def confirm_env(app, database):
    clock = Clock()
    reader = FakeReader()
    service = ToolPresenceService(
        app,
        database,
        reader,
        PresenceMonitor(1.5, clock=clock),
        True,
        clock=clock,
        alarm_confirm_seconds=5.0,
    )
    return service, reader, clock


def test_short_read_gap_is_no_alarm(confirm_env, database):
    service, reader, clock = confirm_env
    make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t = 2
    service.on_round([])  # left, alarm pending
    clock.t = 4
    service.on_round(["T1"])
    clock.t = 4.5
    service.on_round(["T1"])  # back (2 reads within 1 s) before the confirm delay
    clock.t = 20
    service.on_round(["T1"])
    assert service.open_alarms() == [] and reader.beeps == 0
    assert service.diagnostics()["alarms_cancelled_total"] == 1


def test_alarm_after_confirm_delay(confirm_env, database):
    service, reader, clock = confirm_env
    make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t = 2
    service.on_round([])
    clock.t = 6.9
    service.on_round([])
    assert service.open_alarms() == [] and reader.beeps == 0
    clock.t = 7
    service.on_round([])
    assert len(service.open_alarms()) == 1 and reader.beeps == 1


def test_session_started_during_confirm_delay_borrows(confirm_env, database):
    service, reader, clock = confirm_env
    make_tool(database, "T1")

    class SessionStation:
        active = False
        taken = []

        def on_tool_left(self, info):
            if self.active:
                self.taken.append(info["id"])
            return self.active

    station = SessionStation()
    service.station = station
    service.on_round(["T1"])
    clock.t = 2
    service.on_round([])
    station.active = True
    clock.t = 7
    service.on_round([])
    assert station.taken and service.open_alarms() == [] and reader.beeps == 0


def test_background_worker_handles_rounds_off_reader_thread(app, database):
    import threading
    import time

    clock = Clock()
    reader = FakeReader()
    service = ToolPresenceService(
        app,
        database,
        reader,
        PresenceMonitor(5.0, clock=clock),
        True,
        clock=clock,
        background=True,
    )
    make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t = 6
    service.on_round([])
    deadline = (
        time.monotonic() + 15
    )  # the Jetson runs staging tests beside the live app
    while reader.beeps == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    worker = service.diagnostics()["worker"]
    assert worker["stuck"] is False and worker["queue_depth"] >= 0
    service.stop()
    # The worker must be gone before teardown drops the tables it writes.
    for thread in threading.enumerate():
        if thread.name == "tool-presence":
            thread.join(15)
    assert reader.beeps == 1
    assert threading.current_thread().name != "tool-presence"


def test_tile_stays_present_until_alarm_is_confirmed(confirm_env, database):
    service, _, clock = confirm_env
    t = make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t = 2
    service.on_round([])  # left, alarm pending
    assert db.session.get(Tool, int(t["tool_id"])).presence == "present"
    clock.t = 7
    service.on_round([])
    assert db.session.get(Tool, int(t["tool_id"])).presence == "missing"
    assert len(service.open_alarms()) == 1


def test_session_borrow_marks_missing_without_alarm(confirm_env, database):
    service, reader, clock = confirm_env
    t = make_tool(database, "T1")

    class Session:
        def on_tool_left(self, info):
            return True

    service.station = Session()
    service.on_round(["T1"])
    clock.t = 2
    service.on_round([])
    assert db.session.get(Tool, int(t["tool_id"])).presence == "missing"
    clock.t = 7
    service.on_round([])
    assert service.open_alarms() == [] and reader.beeps == 0


def test_start_resets_stale_presence_then_unseen_units_go_missing_without_alarm(
    app, database
):
    seen = make_tool(database, "BOOT-SEEN")
    gone = make_tool(database, "BOOT-GONE")
    for t in (seen, gone):
        database.set_tool_presence(int(t["tool_id"]), "present")
    clock = Clock()
    reader = FakeReader()
    service = ToolPresenceService(
        app, database, reader, PresenceMonitor(5.0, clock=clock), True, clock=clock
    )
    presence = lambda t: db.session.get(Tool, int(t["tool_id"])).presence  # noqa: E731
    assert presence(seen) == "unknown" and presence(gone) == "unknown"
    service.on_round(["BOOT-SEEN"])
    clock.t = 3
    service.on_round(["BOOT-SEEN"])
    assert presence(gone) == "unknown"
    clock.t = 15  # boot grace: a weak tag gets more than one deadline
    service.on_round(["BOOT-SEEN"])
    assert presence(gone) == "unknown"
    clock.t = 16
    service.on_round(["BOOT-SEEN"])
    assert presence(seen) == "present" and presence(gone) == "missing"
    assert service.open_alarms() == [] and reader.beeps == 0
    clock.t = 17
    service.on_round(["BOOT-SEEN", "BOOT-GONE"])
    assert presence(gone) == "present"


def test_reader_stall_sets_unknown_then_resumed_rounds_judge_afresh(env, database):
    from utils.tool_presence import READER_STALL_AFTER

    service, reader, clock = env
    here = make_tool(database, "STALL-HERE")
    gone = make_tool(database, "STALL-GONE")
    presence = lambda t: db.session.get(Tool, int(t["tool_id"])).presence  # noqa: E731
    service.on_round(["STALL-HERE", "STALL-GONE"])
    assert presence(here) == "present" and presence(gone) == "present"
    # Rounds stop (reader unplugged); only the worker's idle ticks arrive.
    clock.t = READER_STALL_AFTER - 1
    service._process([], None, clock.t)
    assert presence(here) == "present"
    clock.t = READER_STALL_AFTER + 1
    service._process([], None, clock.t)
    assert presence(here) == "unknown" and presence(gone) == "unknown"
    # Reader back: one tag still there, the other left meanwhile -> no alarm.
    for dt in (0, 8, 16):
        clock.t = READER_STALL_AFTER + 2 + dt
        service.on_round(["STALL-HERE"])
    assert presence(here) == "present" and presence(gone) == "missing"
    assert service.open_alarms() == [] and reader.beeps == 0


class FakeMultiReader(FakeReader):
    def __init__(self):
        super().__init__()
        self.readers = [FakeReader(), FakeReader()]


def test_stopped_reader_makes_its_tools_unknown_without_alarm(app, database):
    clock = Clock()
    reader = FakeMultiReader()
    service = ToolPresenceService(
        app, database, reader, PresenceMonitor(1.5, clock=clock), True, clock=clock
    )
    top, bottom = (r.listeners[0] for r in reader.readers)
    assert reader.listeners == []  # presence listens to each reader itself
    make_tool(database, "TOP")
    make_tool(database, "LOW")
    top(["TOP"])
    bottom(["LOW"])
    for t in range(1, 32):  # the bottom reader stops, the top one reads on
        clock.t = t
        top(["TOP"])
    assert service.open_alarms() == [] and reader.beeps == 0
    assert Tool.query.filter_by(rfid_uid="LOW").one().presence == "unknown"
    assert Tool.query.filter_by(rfid_uid="TOP").one().presence == "present"


def test_learned_gaps_are_saved_and_loaded(app, database, tmp_path):
    path = str(tmp_path / "profiles.json")
    clock = Clock()
    service = ToolPresenceService(
        app,
        database,
        FakeReader(),
        PresenceMonitor(1.5, clock=clock, max_missing_after=4.5),
        clock=clock,
        profile_path=path,
    )
    service.on_round(["T1"])
    clock.t = 3.0  # a 3 s gap ended by a read: 1.5 x 3 s hits the 4.5 s ceiling
    service.on_round(["T1"])
    service.stop()
    again = ToolPresenceService(
        app,
        database,
        FakeReader(),
        PresenceMonitor(1.5, clock=clock, max_missing_after=4.5),
        clock=clock,
        profile_path=path,
    )
    assert again.monitor.limit_for("T1") == (4.5, True)


def test_unchanged_profiles_are_not_rewritten(app, database, tmp_path, monkeypatch):
    path = str(tmp_path / "profiles.json")
    clock = Clock()
    service = ToolPresenceService(
        app,
        database,
        FakeReader(),
        PresenceMonitor(1.5, clock=clock, max_missing_after=4.5),
        clock=clock,
        profile_path=path,
    )
    service.on_round(["T1"])
    clock.t = 3.0
    service.on_round(["T1"])  # learns a burst
    service._next_profile_save = 0.0
    service._save_profiles(clock.t)
    writes = []
    real_replace = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: (writes.append(b), real_replace(a, b)))
    clock.t = 500.0  # the decayed value differs now, the stored one does not
    service._next_profile_save = 0.0
    service._save_profiles(clock.t)
    assert writes == []


def test_one_stray_read_after_leaving_does_not_write_present(env, database):
    service, _, clock = env
    t = make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t = 6
    service.on_round([])  # left: missing, alarm
    clock.t = 30  # last_seen write interval long passed
    service.on_round(["T1"])  # one stray read: not a return yet
    clock.t = 40
    service.on_round([])
    assert db.session.get(Tool, int(t["tool_id"])).presence == "missing"
    assert len(service.open_alarms()) == 1


def test_stray_read_does_not_close_a_loan(env, database):
    service, _, clock = env
    t = make_tool(database, "T1")
    service.on_round(["T1"])
    database.update_tool_status(str(t["tool_id"]), "borrowed")  # session borrow
    clock.t = 6
    service.on_round([])  # carried away again
    clock.t = 30
    service.on_round(["T1"])  # walks past once
    clock.t = 40
    service.on_round([])
    tool = db.session.get(Tool, int(t["tool_id"]))
    assert tool.presence == "missing" and tool.status == "borrowed"


def test_alarm_beep_is_queued_before_evidence_capture(env, database):
    service, reader, clock = env
    beeps_seen = []
    service.alarm_observer = lambda alarm: beeps_seen.append(reader.beeps)
    make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t = 6
    service.on_round([])
    assert beeps_seen == [1]


def test_boot_sweep_waits_for_every_reader(app, database):
    clock = Clock()
    reader = FakeMultiReader()
    service = ToolPresenceService(
        app, database, reader, PresenceMonitor(5.0, clock=clock), True, clock=clock
    )
    top, bottom = (r.listeners[0] for r in reader.readers)
    gone = make_tool(database, "BOOT-GONE")
    presence = lambda: db.session.get(Tool, int(gone["tool_id"])).presence  # noqa: E731
    for t in (0, 3, 6, 9):  # only the top reader runs
        clock.t = t
        top([])
    assert presence() == "unknown"  # the bottom reader has not looked yet
    bottom([])
    clock.t = 25  # boot grace after the bottom reader's first round (9)
    top([])
    bottom([])
    assert presence() == "missing" and service.open_alarms() == []


class InfoReader(FakeReader):
    def __init__(self, fingerprint):
        super().__init__()
        self._rf_fingerprint = fingerprint


def _profiled_service(app, database, path, reader, clock):
    return ToolPresenceService(
        app,
        database,
        reader,
        PresenceMonitor(1.5, clock=clock, max_missing_after=4.5),
        clock=clock,
        profile_path=path,
    )


def test_profiles_are_versioned_and_reset_when_the_rf_config_changes(
    app, database, tmp_path
):
    import json

    path = str(tmp_path / "profiles.json")
    clock = Clock()
    service = _profiled_service(app, database, path, InfoReader("aaa"), clock)
    service.on_round(["T1"])
    clock.t = 3.0
    service.on_round(["T1"])  # learns a 3 s gap
    service.stop()
    with open(path) as f:
        saved = json.load(f)
    assert saved["version"] == 2 and saved["rf_context"] == ["aaa"]
    assert saved["bursts"] == {"T1": [3.0]}
    same = _profiled_service(app, database, path, InfoReader("aaa"), clock)
    same.on_round([])
    assert same.monitor.limit_for("T1") == (4.5, True)
    changed = _profiled_service(app, database, path, InfoReader("bbb"), clock)
    assert changed.monitor.limit_for("T1") == (4.5, True)  # until the reader reports
    changed.on_round([])
    assert changed.monitor.limit_for("T1") == (1.5, False)


def test_legacy_v1_and_malformed_profiles_load_safely(app, database, tmp_path):
    path = tmp_path / "profiles.json"
    path.write_text('{"T1": [3.0]}')  # v1: bare map
    clock = Clock()
    legacy = _profiled_service(app, database, str(path), InfoReader("aaa"), clock)
    legacy.on_round([])  # adopts the current RF context, keeps the gaps
    assert legacy.monitor.limit_for("T1") == (4.5, True)
    path.write_text('{"version": 2, "rf_context": 5, "bursts": "x"}')
    broken = _profiled_service(app, database, str(path), InfoReader("aaa"), clock)
    assert broken.monitor.profiles() == {}
    path.write_text("not json")
    assert _profiled_service(app, database, str(path), FakeReader(), clock)


def test_shadow_engine_counts_but_never_acts(app, database, tmp_path):
    from utils.presence_v2 import AdaptivePresence

    clock = Clock()
    reader = FakeReader()
    path = str(tmp_path / "profiles.json")
    service = ToolPresenceService(
        app,
        database,
        reader,
        PresenceMonitor(1.5, clock=clock, max_missing_after=4.5),
        True,
        clock=clock,
        profile_path=path,
        shadow=AdaptivePresence(1.5, 4.5, clock=clock),
    )
    make_tool(database, "T1")
    for step in range(1, 200):  # 10 s in the field
        clock.t = step * 0.05
        service.on_round(["T1"])
    for step in range(200, 260):  # then 3 s of rounds without it
        clock.t = step * 0.05
        service.on_round([])
    shadow = service.diagnostics()["shadow"]
    assert shadow["legacy_left_total"] == 1 and shadow["shadow_left_total"] == 1
    assert reader.beeps == 1  # one alarm: the legacy one
    assert "T1" not in str(service.diagnostics())
    service.stop()
    again = ToolPresenceService(
        app,
        database,
        FakeReader(),
        PresenceMonitor(1.5, clock=clock, max_missing_after=4.5),
        clock=clock,
        profile_path=path,
        shadow=AdaptivePresence(1.5, 4.5, clock=clock),
    )
    assert again.shadow.profiles()["T1"]["links"]["0"][1] > 100


def test_v2_engine_acts_and_legacy_is_only_counted(app, database):
    from utils.presence_v2 import AdaptivePresence

    clock = Clock()
    reader = FakeReader()
    service = ToolPresenceService(
        app,
        database,
        reader,
        PresenceMonitor(100, clock=clock),  # legacy never leaves in this test
        True,
        clock=clock,
        shadow=AdaptivePresence(1.5, 4.5, clock=clock),
        shadow_acts=True,
    )
    make_tool(database, "T1")
    for step in range(1, 200):  # 10 s in the field
        clock.t = step * 0.05
        service.on_round(["T1"])
    for step in range(200, 300):  # then 5 s of rounds without it
        clock.t = step * 0.05
        service.on_round([])
    counts = service.diagnostics()["shadow"]
    assert counts["shadow_left_total"] == 1 and "legacy_left_total" not in counts
    assert reader.beeps == 1  # the alarm came from v2
    service.stop()


def test_damaged_profile_falls_back_to_previous_checkpoint(app, database, tmp_path):
    path = tmp_path / "profiles.json"
    (tmp_path / "profiles.json.bak").write_text('{"T1": [3.0]}')
    path.write_text("{broken")
    clock = Clock()
    service = _profiled_service(app, database, str(path), FakeReader(), clock)
    assert service.monitor.limit_for("T1") == (4.5, True)
    path.unlink()  # crash between the two renames
    service = _profiled_service(app, database, str(path), FakeReader(), clock)
    assert service.monitor.limit_for("T1") == (4.5, True)


class FakeActivity:
    """Scripted camera verdicts for the rack gate."""

    def __init__(self):
        self.kind = "quiet"
        self.calls = []
        self.self_tests = []

    def verdict(self, start, end):
        self.calls.append((start, end))
        stats = {"max_reach": 0.0, "active_s": 0.0, "coverage": 1.0, "flags": []}
        return self.kind, "test", stats

    def self_test(self, start, end):
        self.self_tests.append((start, end))

    def diagnostics(self):
        return {}


def gated_service(
    app, database, tmp_path, mode="enforce", confirm=0.0, v2=False, boot_grace=1e9
):
    from utils.presence_v2 import AdaptivePresence
    from utils.rack_activity import RackGate

    clock = Clock()
    reader = FakeReader()
    activity = FakeActivity()
    gate = RackGate(activity, mode, hold_seconds=60, log_path=str(tmp_path / "g.jsonl"))
    service = ToolPresenceService(
        app,
        database,
        reader,
        PresenceMonitor(5.0, clock=clock),
        True,
        clock=clock,
        alarm_confirm_seconds=confirm,
        gate=gate,
        shadow=AdaptivePresence(1.5, 4.5, clock=clock, utc=lambda: 1e9) if v2 else None,
        shadow_acts=v2,
        boot_grace=boot_grace,
    )
    return service, reader, clock, activity, gate


def gate_log(tmp_path):
    import json

    return [
        json.loads(line) for line in (tmp_path / "g.jsonl").read_text().splitlines()
    ]


def leave(service, clock, uid="T1", at=6):
    service.on_round([uid])
    clock.t = at
    service.on_round([])


def test_gate_quiet_then_back_holds_the_alarm(app, database, tmp_path):
    service, reader, clock, activity, gate = gated_service(app, database, tmp_path)
    t = make_tool(database, "T1")
    leave(service, clock)
    assert activity.calls[0] == (-5.0, 6)  # [last_seen - 5 s, decision]
    assert db.session.get(Tool, int(t["tool_id"])).presence == "present"
    assert reader.beeps == 0 and service.open_alarms() == []
    clock.t = 10
    service.on_round(["T1"])
    clock.t = 10.5
    service.on_round(["T1"])  # back
    clock.t = 100
    service.on_round(["T1"])
    assert reader.beeps == 0 and service.open_alarms() == []
    assert gate.diagnostics()["counts"]["gate_avoided"] == 1
    assert gate_log(tmp_path)[-1]["outcome"] == "back"


def test_quiet_hold_greys_the_unit_at_the_deadline_then_activity_alarms(
    app, database, tmp_path
):
    service, reader, clock, activity, gate = gated_service(app, database, tmp_path)
    t = make_tool(database, "T1")
    presence = lambda: db.session.get(Tool, int(t["tool_id"])).presence  # noqa: E731
    leave(service, clock)
    clock.t = 10
    service.on_round(["T1"])  # one stray read is no "back" (legacy engine)
    clock.t = 59.9
    service.on_round([])
    assert reader.beeps == 0 and presence() == "present"
    clock.t = 60  # last_seen 0 + 60 s: probably an RF fade, unit on the rack
    service.on_round([])
    assert reader.beeps == 0 and service.open_alarms() == []
    assert presence() == "unknown" and "T1" in service._held
    assert gate.diagnostics()["counts"]["outcome_faded"] == 1
    assert gate_log(tmp_path)[-1]["outcome"] == "faded"
    clock.t = 600  # the buffer is long past last_seen: only new samples count
    service.on_round([])
    assert activity.calls[-1] == (59.0, 600) and reader.beeps == 0
    activity.kind = "activity"  # somebody at the rack 10 min later
    clock.t = 601
    service.on_round([])
    assert reader.beeps == 1 and presence() == "missing"
    assert gate_log(tmp_path)[-1]["outcome"] == "activity"


def test_fade_skips_a_pre_session_hold_without_consuming_activity(
    app, database, tmp_path
):
    service, reader, clock, activity, gate = gated_service(app, database, tmp_path)
    make_tool(database, "T1")
    leave(service, clock)  # last_seen 0
    record = service._held["T1"][1]
    service.station = type("S", (), {"session_started_at": lambda self: 100.0})()
    clock.t = 150
    service.on_round([])
    assert record["checked_to"] == 6 and "T1" in service._held  # not advanced


def test_faded_hold_shows_missing_once_after_fade_max_and_one_read_returns_it(
    app, database, tmp_path
):
    service, reader, clock, activity, gate = gated_service(app, database, tmp_path)
    service.fade_max = 1800
    t = make_tool(database, "T1")
    presence = lambda: db.session.get(Tool, int(t["tool_id"])).presence  # noqa: E731
    leave(service, clock)
    clock.t = 60
    service.on_round([])
    assert presence() == "unknown"
    clock.t = 1799
    service.on_round([])
    assert presence() == "unknown"
    clock.t = 1801
    service.on_round([])
    assert presence() == "missing" and "T1" in service._held
    assert reader.beeps == 0 and service.open_alarms() == []
    database.set_tool_presence(int(t["tool_id"]), "unknown")
    clock.t = 1900
    service.on_round([])
    assert presence() == "unknown"  # set once, not every round
    service.on_round(["T1"])
    clock.t = 1900.5
    service.on_round(["T1"])
    assert "T1" not in service._held and presence() == "present"


def test_fade_of_a_borrowed_unit_finishes_not_available(app, database, tmp_path):
    service, reader, clock, activity, gate = gated_service(app, database, tmp_path)
    t = make_tool(database, "T1")
    leave(service, clock)
    db.session.get(Tool, int(t["tool_id"])).status = "borrowed"
    db.session.commit()
    clock.t = 60
    service.on_round([])
    assert "T1" not in service._held
    assert gate_log(tmp_path)[-1]["outcome"] == "not_available"
    assert reader.beeps == 0


def test_held_unit_survives_a_short_camera_unknown_not_a_lasting_one(
    app, database, tmp_path
):
    service, reader, clock, activity, gate = gated_service(app, database, tmp_path)
    make_tool(database, "T1")
    leave(service, clock)
    activity.kind = "unknown"  # lights switched on: 3 s warm-up
    for t in (7, 8, 9):
        clock.t = t
        service.on_round([])
    activity.kind = "quiet"
    clock.t = 10
    service.on_round([])
    assert reader.beeps == 0 and "T1" in service._held
    activity.kind = "unknown"  # camera gone for good
    clock.t = 23.9  # unknown since 9 (checked to 10, minus the 1 s overlap)
    service.on_round([])
    assert reader.beeps == 0
    clock.t = 24
    service.on_round([])
    assert reader.beeps == 1 and service._held == {}
    assert gate_log(tmp_path)[-1]["outcome"] == "unknown"


def rounds(service, clock, until, epcs, step=0.5):
    while clock.t < until - 1e-9:
        clock.t = round(clock.t + step, 6)
        service.on_round(epcs)


def test_one_read_returns_every_unit(app, database, tmp_path):
    service, reader, clock, activity, _ = gated_service(
        app, database, tmp_path, v2=True
    )
    t1 = make_tool(database, "T1")
    t2 = make_tool(database, "T2", status="borrowed")
    t3 = make_tool(database, "T3")
    presence = lambda t: db.session.get(Tool, int(t["tool_id"])).presence  # noqa: E731
    rounds(service, clock, 10, ["T1", "T2", "T3"])
    activity.kind = "quiet"
    rounds(service, clock, 20, ["T3"])  # T1 quiet hold, T2 borrowed away
    assert "T1" in service._held and presence(t2) == "missing"
    activity.kind = "activity"
    rounds(service, clock, 30, [])  # T3 leaves with a hand at the rack: alarm
    assert reader.beeps == 2  # T1's hold ends too: activity
    activity.kind = "quiet"
    leave_at = clock.t
    rounds(service, clock, leave_at + 1, ["T1"])
    rounds(service, clock, leave_at + 10, [])
    assert "T1" in service._held
    clock.t += 0.5
    service.on_round(["T1", "T2", "T3"])  # one read each
    assert presence(t1) == "present" and service._held == {}
    assert presence(t2) == "present" and presence(t3) == "present"
    assert service.open_alarms() == []


def test_pre_session_fade_is_not_borrowed_by_the_session(app, database, tmp_path):
    service, reader, clock, _, _ = gated_service(app, database, tmp_path)

    class SessionStation:
        started = None
        taken = []

        def session_started_at(self):
            return self.started

        def on_tool_left(self, info):
            if self.started is not None:
                self.taken.append(info["id"])
            return self.started is not None

    station = SessionStation()
    service.station = station
    t = make_tool(database, "T1")
    leave(service, clock)  # last read at 0
    station.started = 20.0  # session long after the fade
    clock.t = 21
    service.on_round([])
    assert station.taken == [] and "T1" in service._held and reader.beeps == 0
    station.started = None
    clock.t = 60
    service.on_round([])
    assert db.session.get(Tool, int(t["tool_id"])).presence == "unknown"
    assert reader.beeps == 0
    station.started = 3.0  # a session around the last read borrows it
    clock.t = 61
    service.on_round([])
    assert station.taken and service._held == {}


def test_boot_sweep_with_a_quiet_camera_lets_unseen_units_return_on_one_read(
    app, database, tmp_path
):
    service, reader, clock, activity, _ = gated_service(
        app, database, tmp_path, v2=True, boot_grace=15.0
    )
    quiet = make_tool(database, "BOOT-Q")
    borrowed = make_tool(database, "BOOT-B", status="borrowed")
    deleted = make_tool(database, "BOOT-D")
    row = db.session.get(Tool, int(deleted["tool_id"]))
    row.status = "deleted"
    db.session.commit()
    assert sorted(database.unseen_available_tags()) == ["BOOT-Q"]
    presence = lambda t: db.session.get(Tool, int(t["tool_id"])).presence  # noqa: E731
    rounds(service, clock, 15, [])
    assert presence(quiet) == "unknown"  # grace
    rounds(service, clock, 16, [])
    assert presence(quiet) == "missing" and presence(borrowed) == "missing"
    assert activity.calls[-1][0] == 0.5 - 5.0  # since the first round
    clock.t += 0.5
    service.on_round(["BOOT-Q", "BOOT-B", "UNREGISTERED"])
    assert presence(quiet) == "present" and presence(borrowed) == "present"
    assert service.unknown_epcs() == ["UNREGISTERED"]
    assert reader.beeps == 0


def test_boot_sweep_with_camera_activity_returns_on_one_read(app, database, tmp_path):
    service, _, clock, activity, _ = gated_service(
        app, database, tmp_path, v2=True, boot_grace=15.0
    )
    activity.kind = "activity"
    unit = make_tool(database, "BOOT-Q")
    rounds(service, clock, 16, [])
    clock.t += 0.5
    service.on_round(["BOOT-Q"])
    assert db.session.get(Tool, int(unit["tool_id"])).presence == "present"


def test_gate_activity_during_hold_alarms_at_once(app, database, tmp_path):
    service, reader, clock, activity, _ = gated_service(app, database, tmp_path)
    make_tool(database, "T1")
    leave(service, clock)
    activity.kind = "activity"
    clock.t = 7
    service.on_round([])
    assert reader.beeps == 1
    assert gate_log(tmp_path)[-1]["outcome"] == "activity"


def test_gate_unknown_alarms_at_once(app, database, tmp_path):
    service, reader, clock, activity, _ = gated_service(app, database, tmp_path)
    make_tool(database, "T1")
    activity.kind = "unknown"
    leave(service, clock)
    assert reader.beeps == 1 and service._held == {}
    line = gate_log(tmp_path)[-1]
    assert line["verdict"] == "unknown" and line["outcome"] == "alarm"


def test_gate_error_still_alarms(app, database, tmp_path):
    service, reader, clock, _, gate = gated_service(app, database, tmp_path)
    make_tool(database, "T1")

    def broken(*args):
        raise RuntimeError("camera exploded")

    gate.decide = broken
    leave(service, clock)
    assert reader.beeps == 1 and service._held == {}


def test_gate_shadow_alarms_as_before_and_logs(app, database, tmp_path):
    service, reader, clock, _, gate = gated_service(
        app, database, tmp_path, mode="shadow"
    )
    make_tool(database, "T1")
    leave(service, clock)
    assert reader.beeps == 1 and len(service.open_alarms()) == 1
    clock.t = 10
    service.on_round(["T1"])
    service.on_round(["T1"])  # back closes the alarm as before
    assert service.open_alarms() == []
    line = gate_log(tmp_path)[-1]
    assert line["mode"] == "shadow" and line["outcome"] == "back"
    assert gate.diagnostics()["counts"]["shadow_would_avoid"] == 1


def test_gate_skips_session_borrows_and_borrowed_tools(app, database, tmp_path):
    service, reader, clock, activity, _ = gated_service(app, database, tmp_path)

    class Session:
        def on_tool_left(self, info):
            return True

    service.station = Session()
    make_tool(database, "T1")
    leave(service, clock)
    assert activity.calls == [] and reader.beeps == 0
    assert activity.self_tests == [(-5.0, 6)]  # a real take: checks the zones
    service.station = None
    make_tool(database, "T2", status="borrowed")
    leave(service, clock, "T2", at=20)
    assert activity.calls == [] and reader.beeps == 0


def test_session_started_during_hold_borrows(app, database, tmp_path):
    service, reader, clock, _, _ = gated_service(app, database, tmp_path)

    class SessionStation:
        active = False
        taken = []

        def in_session(self):
            return self.active

        def on_tool_left(self, info):
            if self.active:
                self.taken.append(info["id"])
            return self.active

    station = SessionStation()
    service.station = station
    make_tool(database, "T1")
    leave(service, clock)
    station.active = True
    clock.t = 7
    service.on_round([])
    assert station.taken and reader.beeps == 0 and service._held == {}
    assert gate_log(tmp_path)[-1]["outcome"] == "session_borrow"


def test_holds_are_cleared_by_experiment_restart_and_lost(app, database, tmp_path):
    from utils.presence import PresenceEvent

    service, reader, clock, _, _ = gated_service(app, database, tmp_path)
    make_tool(database, "T1")
    leave(service, clock)
    service._handle(PresenceEvent("lost", "T1", 7), 7)
    assert service._held == {}
    service._restart()
    service.monitor.reset()
    leave(service, clock, at=20)
    assert service._held
    service._restart()
    assert service._held == {}

    class Experiment:
        def is_active(self):
            return True

    service.monitor.reset()
    leave(service, clock, at=40)
    service.experiment = Experiment()
    service.on_round([])
    assert service._held == {} and reader.beeps == 0
    assert [line["outcome"] for line in gate_log(tmp_path)] == ["cleared"] * 3


def test_gate_runs_after_the_confirm_delay(app, database, tmp_path):
    service, reader, clock, activity, _ = gated_service(
        app, database, tmp_path, confirm=5.0
    )
    t = make_tool(database, "T1")
    leave(service, clock)  # left at 6, pending until 11
    assert activity.calls == []
    clock.t = 11
    service.on_round([])
    assert activity.calls[0] == (-5.0, 11) and reader.beeps == 0
    assert db.session.get(Tool, int(t["tool_id"])).presence == "present"


def test_shadow_gets_the_round_rssi_from_the_reader(app, database):
    from utils.presence_v2 import AdaptivePresence

    class Recording(AdaptivePresence):
        def update(self, epcs, source=0, rssi=None):
            calls.append(rssi)
            return super().update(epcs, source, rssi=rssi)

    calls = []
    clock = Clock()
    reader = FakeReader()  # no last_round_rssi: a VX6336 or the mock
    for r in (reader, FakeReader()):
        service = ToolPresenceService(
            app,
            database,
            r,
            PresenceMonitor(5.0, clock=clock),
            True,
            clock=clock,
            shadow=Recording(1.5, 4.5, clock=clock),
        )
        if r is not reader:
            r.last_round_rssi = {"T1": -50}
        service.on_round(["T1"])
        service.stop()
    assert calls == [None, {"T1": -50}]


def _two_events(service):
    from utils.presence import PresenceEvent

    return [PresenceEvent("left", "A", 0.0), PresenceEvent("left", "B", 0.0)]


@pytest.mark.parametrize("always", [False, True])
def test_event_handler_error_does_not_skip_next_event(env, monkeypatch, always):
    service, _, _ = env
    monkeypatch.setattr("utils.tool_presence.time.sleep", lambda s: None)
    handled, calls = [], {"n": 0}

    def handle(event, now):
        calls["n"] += 1
        if event.epc == "A" and (always or calls["n"] == 1):
            raise RuntimeError("database is locked")
        handled.append(event.epc)

    monkeypatch.setattr(service, "_handle", handle)
    service._process(_two_events(service), None, 1.0)
    assert handled == (["B"] if always else ["A", "B"])
    errors = service.diagnostics()["event_handler_errors_total"]
    assert errors == (1 if always else 0)


def test_prune_forgets_stale_unknown_tags_but_keeps_registered(env, database):
    service, _, clock = env
    make_tool(database, "T1")
    service.on_round(["T1", "FOREIGN"])
    clock.t = 1.0
    service.on_round([])  # no reads of either; both go missing later
    clock.t = 25 * 3600
    service.on_round([])
    clock.t = 25 * 3600 + 3601
    service.on_round([])
    assert "FOREIGN" not in service._last_read
    assert "FOREIGN" not in service.monitor.snapshot()
    assert "T1" in service._last_read and "T1" in service.monitor.snapshot()


def test_event_is_not_lost_when_the_ingress_queue_is_full(env, database):
    import queue as queue_module
    import threading

    service, _, _ = env
    work = queue_module.Queue(1)
    work.put(([], None, 0.0))
    service._queue = work
    done = threading.Event()
    thread = threading.Thread(
        target=lambda: (service.on_round(["NEW1"]), done.set()), daemon=True
    )
    thread.start()
    thread.join(0.3)
    assert not done.is_set()  # waiting for room, not dropped
    work.get()
    assert done.wait(3)
    events = work.get_nowait()[0]
    assert [(e.kind, e.epc) for e in events] == [("new", "NEW1")]


def test_reregistered_tag_in_the_field_takes_the_new_tool(env, database):
    service, _, _ = env
    old = make_tool(database, "T9")
    service.on_round(["T9"])
    assert service._known["T9"] == int(old["tool_id"])
    service.tool_registered("T9", int(old["tool_id"]) + 100)
    assert service._known["T9"] == int(old["tool_id"]) + 100
