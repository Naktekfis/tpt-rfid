import json

import pytest

import app as app_module
from tests.conftest import TEST_PIN
from tests.test_rfid_reader import inv, make_reader
from tests.test_tool_presence import Clock, FakeReader, make_tool
from tests.test_vx6336 import EPC_A, EPC_B
from utils import vx6336
from utils.experiment_mode import ExperimentMode
from utils.station import Station
from utils.presence import PresenceMonitor
from utils.rfid_reader import RFIDReaderMock
from utils.tool_presence import ToolPresenceService
from utils.uhf_recorder import RackLayout, UHFRecorder


class RawReader(RFIDReaderMock):
    """Mock reader whose raw rounds are pushed by the test."""

    def push(self, epcs, statuses=(0x01,), complete=True, valid=True, t=1.0):
        self._emit_raw_round(
            {
                "t0": t,
                "t1": t + 0.1,
                "statuses": list(statuses),
                "no_response": not statuses,
                "complete": complete,
                "valid": valid,
                "epcs": list(epcs),
            }
        )


def lines(path):
    with open(path) as f:
        return [json.loads(line) for line in f]


@pytest.fixture()
def recorder(tmp_path):
    readers = [RawReader(), RawReader()]
    tools = [{"tool_id": 7, "name": "Tang #1", "epc": "KNOWN"}]
    rec = UHFRecorder(
        str(tmp_path), readers, lambda: tools, lambda: {"app_version": "v1"}
    )
    rec.layout.update({"tools": {"7": {"in_rack": True, "row": 2, "x": 0.25}}})
    return rec, readers, tmp_path


def test_recorder_writes_header_rounds_events_footer(recorder):
    rec, readers, tmp_path = recorder
    readers[0].push(["KNOWN"])  # not recording yet: ignored
    name = rec.start("Rak penuh", "catatan")
    readers[0].push(["KNOWN", "STRANGER"])
    readers[1].push([], statuses=[0x03], complete=False, valid=True)
    readers[1].push([], statuses=[])
    assert rec.event("marker", text="orang di depan rak")
    rec.update_layout({"tools": {"7": {"x": 0.5}}})
    assert rec.stop()
    out = lines(tmp_path / name)
    assert [line["type"] for line in out] == [
        "header",
        "round",
        "round",
        "round",
        "event",
        "event",
        "footer",
    ]
    header = out[0]
    assert header["label"] == "Rak penuh" and header["app_version"] == "v1"
    assert header["rack"]["tools"][0]["epc"] == "KNOWN"
    assert header["rack"]["tools"][0]["dist_cm"] == {"A": 30.0, "B": 20.0}
    assert [r["name"] for r in header["readers"]] == ["A", "B"]
    assert out[1]["epcs"] == ["KNOWN"] and out[1]["unregistered"] == 1
    assert "STRANGER" not in (tmp_path / name).read_text()
    assert out[2]["statuses"] == ["0x03"] and out[2]["complete"] is False
    assert out[3]["no_response"] is True
    assert out[5]["change"] == {"tools": {"7": {"x": 0.5}}}
    assert out[6]["lines"] == 7 and out[6]["reason"] == "stop"
    state = rec.state()
    assert state["counts"][0]["status"] == {"0x01": 1}
    assert state["counts"][1]["no_response"] == 1
    assert state["seen"]["7"]["readers"] == [1, 0]
    assert state["unregistered"] == 1
    [session] = rec.sessions()
    assert session["stop_reason"] == "stop" and session["lines"] == 7


def test_elapsed_stops_counting_after_stop(tmp_path):
    clock = Clock()
    rec = UHFRecorder(str(tmp_path), [], list, clock=clock)
    rec.start("", "")
    clock.t = 5
    rec.stop()
    clock.t = 60
    assert rec.state()["elapsed_s"] == 5


def test_file_without_footer_is_listed_as_interrupted(recorder):
    rec, readers, tmp_path = recorder
    name = rec.start()
    readers[0].push(["KNOWN"])
    rec._file.close()  # a crash: no footer
    rec._file = None
    [session] = UHFRecorder(str(tmp_path), [], list).sessions()
    assert session["file"] == name and session["stop_reason"] == "interrupted"
    assert session["lines"] == 2
    assert rec.path("../etc/passwd") is None and rec.path(name)


def test_layout_persists_and_validates(tmp_path):
    path = str(tmp_path / "layout.json")
    layout = RackLayout(path)
    layout.update(
        {"rack_width_cm": 80, "tools": {"3": {"in_rack": True, "row": 4, "x": 0.333}}}
    )
    again = RackLayout(path)
    assert again.snapshot()["rack_width_cm"] == 80
    assert again.tool(3) == {"in_rack": True, "row": 4, "x": 0.33}
    for bad in (
        {"tools": {"3": {"row": 5}}},
        {"tools": {"3": {"x": 1.5}}},
        {"rack_width_cm": "x"},
        {"tools": {"9": {"row": 1}}},
    ):
        with pytest.raises(ValueError):
            again.update(bad, valid_ids={"3"})


def test_raw_listener_fires_for_rejected_rounds(monkeypatch):
    reader, ser = make_reader([])
    replies = [
        [vx6336.parse_response(frame) for frame in frames]
        for frames in [[inv(EPC_A, status=0x03)], [inv(EPC_B)]]
    ]
    monkeypatch.setattr(reader, "_transact", lambda *args: replies.pop(0))
    raw, presence = [], []
    reader.add_raw_round_listener(raw.append)
    reader.add_round_listener(presence.append)
    reader.poll_once(ser)  # partial: no presence round
    reader.poll_once(ser)
    assert presence == [[EPC_B]]
    assert [r["complete"] for r in raw] == [False, True]
    assert raw[0]["epcs"] == [] and raw[0]["statuses"] == [vx6336.STATUS_INVENTORY_MORE]
    assert raw[1]["epcs"] == [EPC_B] and raw[1]["t1"] >= raw[1]["t0"]


# ---- experiment mode ----


def test_experiment_mode_expires():
    clock = Clock()
    mode = ExperimentMode(clock=clock)
    mode.activate(1)
    assert mode.is_active()
    clock.t = 61
    assert not mode.is_active()
    with pytest.raises(ValueError):
        mode.activate(0)


@pytest.fixture()
def paused_env(app, database):
    clock = Clock()
    mode = ExperimentMode(clock=clock)
    reader = FakeReader()
    service = ToolPresenceService(
        app,
        database,
        reader,
        PresenceMonitor(5.0, clock=clock),
        True,
        clock=clock,
        experiment=mode,
    )
    return service, reader, clock, mode


def test_experiment_pauses_presence_and_resumes_without_alarm(paused_env, database):
    service, reader, clock, mode = paused_env
    make_tool(database, "T1")
    service.on_round(["T1"])
    mode.activate(10)
    clock.t = 6
    service.on_round([])  # tool gone during the experiment
    clock.t = 12
    service.on_round([])
    assert service.open_alarms() == [] and reader.beeps == 0
    mode.deactivate()
    clock.t = 13
    service.on_round([])  # resume: judged afresh, as on boot
    clock.t = 29  # past the boot grace (15 s)
    service.on_round([])
    assert service.open_alarms() == [] and reader.beeps == 0
    from utils import Tool

    assert Tool.query.filter_by(rfid_uid="T1").one().presence == "missing"


def test_experiment_drops_pending_alarm(app, database):
    clock = Clock()
    mode = ExperimentMode(clock=clock)
    reader = FakeReader()
    service = ToolPresenceService(
        app,
        database,
        reader,
        PresenceMonitor(5.0, clock=clock),
        True,
        clock=clock,
        experiment=mode,
        alarm_confirm_seconds=3,
    )
    make_tool(database, "T1")
    service.on_round(["T1"])
    clock.t = 6
    service.on_round([])  # left: alarm pending for 3 s
    mode.activate(10)
    clock.t = 10
    service.on_round([])
    assert service._pending == {} and service.open_alarms() == []


def test_station_refuses_card_in_experiment(app, database, student):
    mode = ExperimentMode()
    station = Station(app, database, experiment=mode)
    mode.activate(5)
    assert station.on_card("ANY") == "unknown_card"
    state = station.state_dict()
    assert state["reason"] == "experiment" and state["experiment_mode"] is True
    assert station.start_session(student) is False


# ---- routes ----


@pytest.fixture()
def rec_routes(tmp_path, monkeypatch):
    rec = app_module.uhf_recorder
    monkeypatch.setattr(rec, "directory", str(tmp_path))
    monkeypatch.setattr(rec, "layout", RackLayout(str(tmp_path / "layout.json")))
    yield rec
    rec.stop()
    app_module.experiment_mode.deactivate()


def login(client):
    assert client.post("/api/admin/login", json={"pin": TEST_PIN}).status_code == 200


def test_page_and_apis_require_admin(client, rec_routes):
    page = client.get("/admin/uhf-recording", headers={"Accept": "text/html"})
    assert page.status_code == 302
    for url in ("/api/admin/uhf-recording/state", "/api/admin/uhf-recording/sessions"):
        assert (
            client.get(url, headers={"Accept": "application/json"}).status_code == 401
        )
    for url in ("start", "stop", "event", "layout", "experiment", "experiment/stop"):
        assert (
            client.post("/api/admin/uhf-recording/" + url, json={}).status_code == 401
        )


def test_recording_round_trip_via_api(admin_client, rec_routes, database):
    login(admin_client)
    tool = make_tool(database, "EPC-R1")
    assert admin_client.get("/admin/uhf-recording").status_code == 200
    r = admin_client.post(
        "/api/admin/uhf-recording/layout",
        json={"tools": {tool["tool_id"]: {"in_rack": True, "row": 3}}},
    )
    assert r.status_code == 200
    assert (
        admin_client.post(
            "/api/admin/uhf-recording/layout", json={"tools": {"99999": {"row": 1}}}
        ).status_code
        == 400
    )
    tools = admin_client.get("/api/admin/uhf-recording/tools").get_json()["tools"]
    assert tools[0]["row"] == 3 and "status" not in tools[0]
    start = admin_client.post("/api/admin/uhf-recording/start", json={"label": "uji"})
    assert start.status_code == 200
    assert (
        admin_client.post("/api/admin/uhf-recording/start", json={}).status_code == 409
    )
    assert (
        admin_client.post(
            "/api/admin/uhf-recording/event", json={"text": "x"}
        ).status_code
        == 200
    )
    state = admin_client.get("/api/admin/uhf-recording/state").get_json()
    assert state["recording"] and state["markers"][0]["text"] == "x"
    assert admin_client.post("/api/admin/uhf-recording/stop").status_code == 200
    name = start.get_json()["file"]
    sessions = admin_client.get("/api/admin/uhf-recording/sessions").get_json()[
        "sessions"
    ]
    assert sessions[0]["file"] == name
    download = admin_client.get("/api/admin/uhf-recording/sessions/" + name)
    assert download.status_code == 200 and b'"type":"footer"' in download.data
    download.close()


def test_experiment_activation_needs_pin_and_no_session(
    admin_client, rec_routes, student
):
    login(admin_client)
    url = "/api/admin/uhf-recording/experiment"
    assert admin_client.post(url, json={"pin": "000000"}).status_code == 401
    assert not app_module.experiment_mode.is_active()
    app_module.station.start_session(student)
    assert admin_client.post(url, json={"pin": TEST_PIN}).status_code == 409
    app_module.station._to_idle()
    assert (
        admin_client.post(url, json={"pin": TEST_PIN, "minutes": True}).status_code
        == 400
    )
    assert admin_client.post(url, json={"pin": TEST_PIN}).status_code == 200
    state = admin_client.get("/api/admin/uhf-recording/state").get_json()
    assert state["experiment"]["active"] and state["experiment"]["remaining_s"] > 7000
    assert admin_client.get("/api/station/state").get_json()["experiment_mode"] is True
    assert admin_client.post(url + "/stop").status_code == 200
    assert not app_module.experiment_mode.is_active()


def test_header_scan_mode_and_accepted_flag_come_from_the_readers(recorder):
    rec, readers, tmp_path = recorder
    for r in readers:
        r.scan_mode = "strict_alternate"
    name = rec.start()
    readers[0]._emit_raw_round(
        {
            "t0": 1.0,
            "t1": 1.1,
            "statuses": [1],
            "complete": True,
            "valid": True,
            "accepted_for_presence": True,
            "epcs": ["KNOWN"],
        }
    )
    readers[1].push([])  # an old-style raw round: not accepted
    rec.stop()
    out = lines(tmp_path / name)
    assert out[0]["scan_mode"] == "strict_alternate"
    assert out[0]["recorder_version"] == 3
    rounds = [line for line in out if line["type"] == "round"]
    assert [r["accepted"] for r in rounds] == [True, False]
    readers[1].scan_mode = "single"
    rec.start()
    assert rec._scan_mode() == "mixed"
    rec.stop()


def test_recorder_writes_camera_activity_lines(recorder):
    rec, _, tmp_path = recorder
    sample = {"t": 1.0, "reach": 0.03, "approach": 0.0, "active": True, "flags": []}
    rec.on_activity(sample)  # not recording: ignored
    name = rec.start("gate")
    rec.on_activity(sample)
    rec.stop()
    written = [line for line in lines(tmp_path / name) if line["type"] == "activity"]
    assert written == [dict(sample, type="activity")]


def test_recorder_keeps_rssi_and_confirms_of_registered_tags_only(recorder):
    rec, readers, tmp_path = recorder
    name = rec.start()
    raw = {"t0": 1.0, "t1": 1.1, "epcs": ["KNOWN", "STRANGER"]}
    readers[0]._emit_raw_round({**raw, "rssi": {"KNOWN": -50, "STRANGER": -40}})
    for epc in ("KNOWN", "STRANGER"):
        readers[0]._emit_raw_round(
            {"kind": "confirm", "t0": 2.0, "t1": 3.0, "epc": epc, "seen": True}
        )
    rec.stop()
    out = lines(tmp_path / name)
    (round_line,) = [line for line in out if line["type"] == "round"]
    assert round_line["rssi"] == {"KNOWN": -50}
    confirms = [line for line in out if line["type"] == "confirm"]
    assert confirms[0]["epc"] == "KNOWN" and "epc" not in confirms[1]
    assert "STRANGER" not in (tmp_path / name).read_text()
