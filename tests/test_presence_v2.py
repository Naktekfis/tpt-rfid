import math

from utils.presence import PresenceMonitor
from utils.presence_v2 import AdaptivePresence


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def engine(**kw):
    clock = Clock()
    return AdaptivePresence(1.5, 4.5, clock=clock, utc=lambda: 1e9, **kw), clock


def run(e, clock, until, epcs, step=0.05, reader=0, start=None):
    """Rounds of one reader every `step` s; returns (time, event) pairs."""
    out = []
    t = clock.t if start is None else start
    while t < until - 1e-9:
        t = round(t + step, 6)
        clock.t = t
        out += [(t, ev) for ev in e.update(epcs, reader)]
    return out


def kinds(events):
    return [(ev.kind, ev.epc) for _, ev in events]


def test_first_sighting_needs_two_reads_apart():
    e, clock = engine()
    assert e.update(["T1"]) == []
    clock.t = 0.1
    assert e.update(["T1"]) == []  # two reads, but no dwell yet
    clock.t = 0.35
    assert kinds([(0, ev) for ev in e.update(["T1"])]) == [("new", "T1")]


def test_stable_tag_leaves_at_the_minimum_deadline_with_evidence():
    e, clock = engine()
    run(e, clock, 10, ["T1"])  # mature: read every round
    events = run(e, clock, 13, [])
    ((t, ev),) = [x for x in events if x[1].kind == "left"]
    assert 11.5 < t <= 11.6  # 1.5 s after the last read
    assert e.diagnostics()["left_verified_absence_total"] == 1


def test_gap_ending_a_missing_episode_is_not_learned():
    legacy = PresenceMonitor(1.5, clock=Clock(), max_missing_after=4.5)
    e, clock = engine()
    legacy._clock = clock
    for engine_ in (e, legacy):
        clock.t = 0.0
        run(engine_, clock, 10, ["T1"])
        run(engine_, clock, 13, [])  # lifted for 3 s: missing
        run(engine_, clock, 14, ["T1"])  # put back: returns
    assert legacy.limit_for("T1")[0] == 4.5  # legacy learned the removal
    assert e._limit(e._tags["T1"]) == 1.5
    assert e.diagnostics()["uncertain_returns_total"] == 1


def test_robust_quantile_ignores_one_long_burst():
    e, clock = engine()
    run(e, clock, 1, ["T1"])
    for _ in range(40):  # 40 trusted 0.6 s bursts
        run(e, clock, clock.t + 0.6, [], step=0.6)
        run(e, clock, clock.t + 0.2, ["T1"])
    run(e, clock, clock.t + 2.5, [], step=2.5)  # one 2.5 s burst, still present
    run(e, clock, clock.t + 0.2, ["T1"])
    assert e._limit(e._tags["T1"]) == 1.5  # 1.5 x q95(0.6) < floor
    legacy_rule = min(4.5, 1.5 * 2.5)
    assert legacy_rule == 3.75


def test_weak_tag_waits_for_evidence_but_never_past_the_cap():
    e, clock = engine()
    run(e, clock, 0.4, ["W"])  # confirmed
    for _ in range(80):  # read ~1 round in 4 for a long time
        run(e, clock, clock.t + 0.15, [])
        run(e, clock, clock.t + 0.05, ["W"])
    last = clock.t
    events = run(e, clock, last + 6, [])
    ((t, _),) = [x for x in events if x[1].kind == "left"]
    assert last + 1.5 < t <= last + 4.5 + 0.05


def test_pass_by_reads_are_not_a_return():
    e, clock = engine()
    run(e, clock, 5, ["T1"])
    run(e, clock, 8, [])
    assert e._tags["T1"].state == "missing"
    assert kinds(run(e, clock, 8.15, ["T1"])) == []  # 3 reads in 0.15 s
    run(e, clock, 12, [])
    assert kinds(run(e, clock, 12.5, ["T1"])) == [("back", "T1")]


def test_stray_reader_is_not_required_and_its_stall_loses_nothing():
    e, clock = engine()
    run(e, clock, 0.4, ["T1"])
    clock.t = 0.42
    e.update(["T1"], 1)  # reader B reads it once, then stops for good
    events = run(e, clock, 40, ["T1"])
    assert e._tags["T1"].state == "present"
    assert not any(ev.kind == "lost" for _, ev in events)


def test_only_reader_stall_makes_its_tags_lost_not_missing():
    e, clock = engine()
    run(e, clock, 0.4, ["B1"], reader=1)
    run(e, clock, 40, [], reader=0)  # reader 1 silent from now on
    assert e.diagnostics()["lost_total"] == 1
    assert e.diagnostics().get("left_total", 0) == 0


def test_drift_restarts_learning():
    e, clock = engine()
    run(e, clock, 400, ["T1"])  # p ~ 1
    for _ in range(800):  # then 1 round in 3 for 2 min (still present)
        run(e, clock, clock.t + 0.1, [])
        run(e, clock, clock.t + 0.05, ["T1"])
    assert e.diagnostics()["drift_resets_total"] >= 1


def test_common_mode_dropout_is_counted_not_suppressed():
    e, clock = engine()
    tags = ["A", "B", "C", "D"]
    run(e, clock, 10, tags)
    events = run(e, clock, 13, [])
    assert e.diagnostics()["common_mode_dropouts_total"] == 1
    assert sorted(ev.epc for _, ev in events if ev.kind == "left") == tags


def test_hint_points_at_the_reader_that_sees_the_suspect():
    e, clock = engine()
    for _ in range(200):  # only reader 1 sees T1; reader 0 runs too
        clock.t += 0.05
        e.update([], 0)
        clock.t += 0.05
        e.update(["T1"], 1)
    assert e.hint is None  # nothing suspect
    for _ in range(18):  # 0.9 s silent: past half the 1.5 s deadline
        clock.t += 0.05
        e.update([], 0)
    assert e._tags["T1"].state == "suspect" and e.hint == 1


def test_profiles_round_trip_and_reject_bad_values():
    e, clock = engine()
    run(e, clock, 10, ["T1"])
    run(e, clock, 10.8, [])
    run(e, clock, 11, ["T1"])
    saved = e.profiles()
    assert saved["T1"]["gaps"][0][0] >= 0.5 and "0" in saved["T1"]["links"]
    again, _ = engine()
    again.load_profiles(saved)
    assert again.profiles() == saved
    bad, _ = engine()
    bad.load_profiles(
        {"X": {"gaps": [[math.inf, 1], [True, 1], "x"], "links": {"0": [5, 1]}}, 3: {}}
    )
    bad.load_profiles("nope")
    assert bad.profiles() == {}


def test_reset_keeps_learning_and_rejudges_as_on_boot():
    e, clock = engine()
    run(e, clock, 10, ["T1"])
    e.reset()
    assert e._tags["T1"].links[0].mature
    assert kinds(run(e, clock, 10.5, ["T1"])) == [("new", "T1")]


def test_limit_for_reports_the_learned_deadline():
    clock = Clock()
    e = AdaptivePresence(1.5, 4.5, clock=clock)
    assert e.limit_for("A") == (1.5, False)
    e.update(["A"])
    clock.t = 0.5
    e.update(["A"])
    clock.t = 4.0  # 3.5 s trusted gap: cold rule 1.5 x 3.5 capped at 4.5
    e.update(["A"])
    assert e.limit_for("A") == (4.5, True)


def test_clear_profiles_keeps_runtime_state_so_a_present_tag_still_leaves():
    e, clock = engine()
    run(e, clock, 10, ["T1"])
    e.clear_profiles()
    events = run(e, clock, 20, [])
    assert ("left", "T1") in kinds(events)


def test_gap_longer_than_max_missing_is_not_learned():
    e, clock = engine()
    run(e, clock, 5, ["T1"])
    clock.t += 20  # reader paused, no rounds
    e.update(["T1"])
    assert e.profiles()["T1"]["gaps"] == []
