import json

import numpy as np
import pytest

pytest.importorskip("cv2")

from utils.camera import MockCamera  # noqa: E402
from utils.rack_activity import (  # noqa: E402
    NullActivity,
    RackActivity,
    RackGate,
    parse_zones,
    verdict,
)

ZONES = {"reach": [[0.3, 0.3], [0.7, 0.3], [0.7, 0.7], [0.3, 0.7]]}


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


class Camera:
    frame = None
    stamp = None

    def read_stamped(self):
        if self.frame is None:
            return None, None
        return self.frame.copy(), self.stamp


class Rig:
    """RackActivity on a synthetic textured scene (8 px blocks) with sensor
    noise, sampled at 5 Hz on a fake clock."""

    def __init__(self, tmp_path, zones=ZONES):
        rng = np.random.RandomState(0)
        gray = np.kron(rng.randint(40, 215, (60, 80)), np.ones((8, 8)))
        self.base = np.dstack([gray] * 3).astype(np.uint8)
        self.noise = [rng.randint(-2, 3, self.base.shape) for _ in range(4)]
        self.clock = Clock()
        self.camera = Camera()
        self.camera.frame, self.camera.stamp = self.base, 0.0
        self.activity = RackActivity(
            self.camera, str(tmp_path / "zones.json"), clock=self.clock
        )
        self.path = tmp_path / "zones.json"
        if zones:
            self.activity.save_zones(zones)
        self.n = 0

    def run(self, count, frame=None, noisy=True, stale=0.0, every=1):
        for _ in range(count):
            self.n += 1
            self.clock.t += 0.2
            if self.n % every:
                continue  # no tick: a hole in the samples
            image = self.base if frame is None else frame
            if noisy:
                image = np.clip(image + self.noise[self.n % 4], 0, 255)
            self.camera.frame = image.astype(np.uint8)
            self.camera.stamp = self.clock.t - stale
            self.activity.tick()

    def verdict(self, seconds=5.0):
        return self.activity.verdict(self.clock.t - seconds, self.clock.t)


def blob(base, x0, y0, size=60):
    out = base.copy()
    out[y0 : y0 + size, x0 : x0 + size] = 0
    return out


def test_static_scene_is_quiet(tmp_path):
    rig = Rig(tmp_path)
    rig.run(40)
    assert rig.verdict()[:2] == ("quiet", "no_reach")
    assert rig.verdict()[2]["coverage"] == 1.0


def test_blob_in_reach_zone_is_activity(tmp_path):
    rig = Rig(tmp_path)
    rig.run(40)
    rig.run(3, blob(rig.base, 300, 220))
    rig.run(5)
    kind, _, stats = rig.verdict()
    assert kind == "activity" and stats["max_reach"] >= 0.02 and stats["active_s"] > 0


def test_blob_outside_zone_is_quiet(tmp_path):
    rig = Rig(tmp_path)
    rig.run(40)
    rig.run(5, blob(rig.base, 10, 10))
    assert rig.verdict()[0] == "quiet"


def test_brightness_jump_is_unknown(tmp_path):
    rig = Rig(tmp_path)
    rig.run(40)
    rig.run(5, np.clip(rig.base.astype(int) + 60, 0, 255))
    assert rig.verdict()[:2] == ("unknown", "global_change")
    rig.run(45, np.clip(rig.base.astype(int) + 60, 0, 255))  # 3 s warm-up + 5 s
    assert rig.verdict()[0] == "quiet"


def test_frozen_and_stale_frames_are_unknown(tmp_path):
    rig = Rig(tmp_path)
    rig.run(40)
    rig.run(25, noisy=False)  # the same pixels again and again
    assert rig.verdict()[:2] == ("unknown", "frozen")
    stale = Rig(tmp_path)
    stale.run(40)
    stale.run(25, stale=1.0)  # older than 0.5 s: skipped
    assert stale.verdict()[:2] == ("unknown", "coverage")


def test_low_coverage_is_unknown(tmp_path):
    rig = Rig(tmp_path)
    rig.run(40)
    rig.run(25, every=2)  # half the samples
    assert rig.verdict()[:2] == ("unknown", "coverage")


def test_moved_camera_is_unknown_until_zones_are_saved_again(tmp_path):
    rig = Rig(tmp_path)
    rig.run(40)
    shifted = np.roll(rig.base, 10, axis=1)
    rig.run(320, shifted)  # the model learns the shifted view; checked at 60 s
    assert rig.activity.moved
    assert rig.verdict()[:2] == ("unknown", "camera_moved")
    rig.camera.frame = shifted
    rig.activity.save_zones(ZONES)
    rig.run(40, shifted)
    assert rig.verdict()[0] == "quiet"


def test_without_zones_or_camera_the_verdict_is_unknown(tmp_path):
    rig = Rig(tmp_path, zones=None)
    rig.run(10)
    assert rig.verdict()[:2] == ("unknown", "zones_unset")
    assert NullActivity().verdict(0, 5)[0] == "unknown"
    mock = RackActivity(MockCamera(), str(tmp_path / "zones.json"))
    assert mock.camera.read_stamped() == (None, None)
    mock.tick()
    assert mock.verdict(0, 5)[0] == "unknown"
    unhealthy = Rig(tmp_path)
    unhealthy.activity.condition = lambda: "suspected_obstruction"
    unhealthy.run(40)
    assert unhealthy.verdict()[:2] == ("unknown", "camera_suspected_obstruction")


def test_failing_self_test_makes_the_gate_unknown(tmp_path):
    rig = Rig(tmp_path)
    rig.run(40)
    for _ in range(3):  # session takes the camera did not see
        rig.activity.self_test(rig.clock.t - 5, rig.clock.t)
    assert rig.activity.diagnostics()["self_test"]["failing"]
    assert rig.verdict()[:2] == ("unknown", "self_test")


def test_zones_are_validated_and_stored_with_a_reference(tmp_path):
    rig = Rig(tmp_path)
    stored = json.loads(rig.path.read_text())
    assert stored["reach"] == ZONES["reach"] and stored["exclude"] == []
    assert (tmp_path / stored["reference"]).is_file()
    for bad in (
        {},
        {"reach": [[0, 0], [1, 1]]},
        {"reach": [[0, 0], [1, 1], [1.5, 0]]},
        {"reach": [[0, 0], [1, 1], [True, 0]]},
        {"reach": ZONES["reach"], "exclude": [[[0, 0]]]},
        {"reach": [[1, 0], [1, 0.5], [1, 1]]},  # zero width: empty crop
        {"reach": ZONES["reach"], "min_reach": 0},
        {"reach": ZONES["reach"], "min_blob": "big"},
    ):
        with pytest.raises(ValueError):
            parse_zones(bad)


def test_listener_gets_every_sample(tmp_path):
    rig = Rig(tmp_path)
    seen = []
    rig.activity.add_listener(seen.append)
    rig.run(3)
    assert len(seen) == 3 and set(seen[0]) == {
        "t",
        "reach",
        "approach",
        "active",
        "flags",
    }


def sample(t, active=False, flags=()):
    return {
        "t": t,
        "reach": 0.1 if active else 0.0,
        "active": active,
        "flags": list(flags),
    }


def test_verdict_on_sample_lists():
    steady = [sample(i / 5) for i in range(26)]
    assert verdict(steady, 0, 5)[0] == "quiet"
    assert verdict(steady[:10] + [sample(2, True)] + steady[11:], 0, 5)[0] == "activity"
    holed = [s for s in steady if not 2 < s["t"] < 3.2]
    assert verdict(holed, 0, 5)[:2] == ("unknown", "gap")
    flagged = steady[:5] + [sample(1, flags=["warmup"])] + steady[6:]
    assert verdict(flagged, 0, 5)[:2] == ("unknown", "warmup")
    assert verdict([], 0, 5)[:2] == ("unknown", "coverage")


def test_gate_logs_each_decision(tmp_path):
    class Scripted:
        def verdict(self, start, end):
            return (
                "activity",
                "reach",
                {"max_reach": 0.1, "active_s": 1.0, "coverage": 1.0, "flags": []},
            )

        def diagnostics(self):
            return {}

    log = tmp_path / "gate.jsonl"
    gate = RackGate(Scripted(), "shadow", log_path=str(log))
    kind, _ = gate.decide(7, "E1", 10.0, 12.0)
    line = json.loads(log.read_text())
    assert kind == "activity" and line["outcome"] == "alarm"
    assert line["tool_id"] == 7 and line["mode"] == "shadow" and "due" not in line
    assert RackGate(Scripted(), "bogus").mode == "off"


def test_gate_routes_need_admin_and_validate_zones(tmp_path):
    from functools import wraps
    from unittest.mock import Mock

    from flask import Flask, jsonify, session

    from routes.security_routes import create_security_blueprint
    from utils.security import SecurityService

    def admin_required(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            if not session.get("admin"):
                return jsonify(success=False), 401
            return function(*args, **kwargs)

        return wrapper

    rig = Rig(tmp_path)
    rig.run(3)
    service = SecurityService(Mock(), Mock(), tmp_path / "security")
    service.record_gate_hold({"tool_id": 3})  # audit record: not in the list
    database = Mock()
    database.get_alarm_history.return_value = []
    flask_app = Flask(__name__)
    flask_app.secret_key = "synthetic-test-only"
    gate = RackGate(rig.activity, "shadow")
    flask_app.register_blueprint(
        create_security_blueprint(service, database, admin_required, gate)
    )
    client = flask_app.test_client()
    root = "/api/admin/security/rack-gate"
    assert client.get(root).status_code == 401
    assert client.get(root + "/view.jpg").status_code == 401
    assert client.post(root + "/zones", json=ZONES).status_code == 401
    with client.session_transaction() as browser:
        browser["admin"] = True
    status = client.get(root).json
    assert status["mode"] == "shadow" and status["camera"]["zones_set"]
    view = client.get(root + "/view.jpg")
    assert view.status_code == 200 and view.data[:2] == b"\xff\xd8"
    bad = client.post(root + "/zones", json={"reach": [[0, 0], [2, 2], [0, 1]]})
    assert bad.status_code == 400
    assert client.post(root + "/zones", json=ZONES).json["success"]
    assert client.get("/api/admin/security").json["events"] == []


def test_app_gate_is_off_by_default(admin_client):
    from tests.conftest import admin_session

    root = "/api/admin/security/rack-gate"
    assert admin_client.get(root).status_code != 200
    admin_session(admin_client)
    assert admin_client.get(root).json["mode"] == "off"
    assert admin_client.post(root + "/zones", json=ZONES).status_code == 409
    assert admin_client.get(root + "/view.jpg").status_code == 404


def test_min_reach_ignores_a_small_far_blob(tmp_path):
    # Camera on the rack facing the room: only a big (near) blob counts.
    rig = Rig(tmp_path, zones=dict(ZONES, min_reach=0.5))
    rig.run(40)
    rig.run(3, blob(rig.base, 300, 220))
    rig.run(5)
    kind, _, stats = rig.verdict()
    assert kind == "quiet" and stats["max_reach"] > 0


def test_moved_clears_after_three_passing_checks(tmp_path):
    rig = Rig(tmp_path)
    rig.run(40)
    rig.activity.moved, rig.activity._move_ok = True, 0  # an earlier check failed
    for _ in range(2):
        rig.activity._check_moved(None)
    assert rig.activity.moved
    rig.activity._check_moved(None)
    assert not rig.activity.moved
    assert rig.verdict()[0] == "quiet"


def dark_rig(tmp_path, dark_quiet):
    rig = Rig(tmp_path)
    rig.activity.dark_quiet = dark_quiet
    rig.run(40)
    rig.activity.condition = lambda: "suspected_obstruction"  # lights off
    rig.run(320, rig.base // 12)  # past a move check on the dark background
    return rig


def test_dark_room_never_counts_as_a_moved_camera(tmp_path):
    rig = dark_rig(tmp_path, dark_quiet=False)
    assert not rig.activity.moved
    assert rig.activity.move_check["reason"] == "dark"
    assert rig.verdict()[:2] == ("unknown", "camera_suspected_obstruction")


def test_dark_quiet_flag_judges_stable_darkness_from_the_samples(tmp_path):
    rig = dark_rig(tmp_path, dark_quiet=True)
    assert rig.verdict()[0] == "quiet"
    rig.run(25, rig.base // 12, noisy=False)  # black repeats: frames still arrive
    assert rig.verdict()[0] == "quiet"
    rig.activity.condition = lambda: "unavailable"
    assert rig.verdict()[0] == "unknown"


def test_check_since_judges_only_new_samples_and_tolerates_short_unknown():
    class Scripted:
        kind = "quiet"
        calls = []

        def verdict(self, start, end):
            self.calls.append((start, end))
            stats = {"max_reach": 0.0, "active_s": 0.0, "coverage": 1.0, "flags": []}
            return self.kind, "test", stats

    activity = Scripted()
    gate = RackGate(activity, "enforce", unknown_seconds=15)
    _, record = gate.decide(1, "E1", 10.0, 12.0)
    assert gate.check_since(record, 20.0) == "quiet"
    assert activity.calls[-1] == (11.0, 20.0)
    activity.kind = "unknown"
    assert gate.check_since(record, 30.0) == "quiet"  # unknown since 19
    assert gate.check_since(record, 34.0) == "unknown"
    activity.kind = "activity"
    assert gate.check_since(record, 35.0) == "activity"


def test_check_since_window_floor_survives_frame_lag_and_still_sees_a_grab(tmp_path):
    rig = Rig(tmp_path)
    gate = RackGate(rig.activity, "enforce")
    rig.run(25, stale=0.2)  # 5 Hz, every frame 0.2 s late
    _, record = gate.decide(1, "E1", rig.clock.t - 1.0, rig.clock.t)
    kinds = []
    for _ in range(40):
        rig.run(1, stale=0.2)
        for now in (rig.clock.t, rig.clock.t + 0.1):  # check every 0.1 s
            kinds.append(gate.check_since(record, now))
    assert set(kinds) == {"quiet"}
    rig.run(3, blob(rig.base, 240, 180), stale=0.2)  # a grab inside the window
    assert gate.check_since(record, rig.clock.t) == "activity"


def test_save_zones_writes_through_tmp_and_replace(tmp_path, monkeypatch):
    import os

    replaced = []
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: (replaced.append((a, b)), real(a, b))[1])
    Rig(tmp_path)
    ref = str(tmp_path / "zones_ref.png")
    assert replaced == [(ref + ".tmp.png", ref), (str(tmp_path / "zones.json") + ".tmp", str(tmp_path / "zones.json"))]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["zones.json", "zones_ref.png"]
