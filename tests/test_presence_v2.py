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


def test_first_sighting_on_one_read():
    e, clock = engine()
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


def test_one_read_is_a_return():
    e, clock = engine()
    run(e, clock, 5, ["T1"])
    run(e, clock, 8, [])
    assert e._tags["T1"].state == "missing"
    clock.t = 8.05
    assert kinds([(0, ev) for ev in e.update(["T1"])]) == [("back", "T1")]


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


def test_limit_for_reports_the_learned_deadline(monkeypatch):
    monkeypatch.setattr("utils.presence_v2.BLIND_AFTER", 1e9)  # no empty rounds here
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


# ---- RSSI (RFID_RSSI_MODE) ----

STRONG, WEAK = -45, -66


def engine14(**kw):
    """The app's cap: 15 s alarm max - 0.5 s confirm."""
    clock = Clock()
    return AdaptivePresence(1.5, 14.5, clock=clock, utc=lambda: 1e9, **kw), clock


def run_rssi(e, clock, until, rssi, step=0.05, reader=0):
    """Like run(), every round reads the tags of `rssi` ({epc: dBm or [dBm,...]})."""
    out = []
    n = 0
    while clock.t < until - 1e-9:
        clock.t = round(clock.t + step, 6)
        values = {
            epc: v[n % len(v)] if isinstance(v, list) else v for epc, v in rssi.items()
        }
        n += 1
        out += [(clock.t, ev) for ev in e.update(list(values), reader, rssi=values)]
    return out


def lefts(events, epc):
    return [t for t, ev in events if ev.kind == "left" and ev.epc == epc]


def weak_tag_leaves(mode, back_after=None):
    e, clock = engine14(rssi_mode=mode)
    run_rssi(e, clock, 10, {"S": STRONG, "W": WEAK})
    last = clock.t
    events = run_rssi(e, clock, last + (back_after or 20), {"S": STRONG})
    if back_after:
        events += run_rssi(e, clock, clock.t + 1, {"S": STRONG, "W": WEAK})
    return e, last, events


def test_rssi_absent_or_off_changes_nothing():
    plain, c1 = engine14()
    off, c2 = engine14()
    enforce, c3 = engine14(rssi_mode="enforce")
    rounds = [["A", "B"]] * 200 + [["A"]] * 100 + [["A", "B"]] * 40
    out = [[], [], []]
    for epcs in rounds:
        for i, (e, c) in enumerate(((plain, c1), (off, c2), (enforce, c3))):
            c.t = round(c.t + 0.05, 6)
            rssi = {x: WEAK for x in epcs} if i == 1 else None
            out[i] += [(ev.kind, ev.epc, ev.at) for ev in e.update(epcs, 0, rssi=rssi)]
    assert out[0] == out[1] == out[2] and ("left", "B", 11.55) in out[0]


def test_weak_margin_holds_to_the_cap_in_enforce_never_past_it():
    e, last, events = weak_tag_leaves("off")
    assert lefts(events, "W")[0] <= last + 1.6
    e, last, events = weak_tag_leaves("enforce")
    (t,) = lefts(events, "W")
    assert last + 14.5 < t <= last + 14.5 + 0.05
    d = e.diagnostics()
    assert d["rssi_holds_weak_total"] == 1 and d["left_deadline_total"] == 1
    assert d["rssi_hold_real_total"] == 1 and "rssi_hold_saved_total" not in d
    # a weak tag back before the cap raises nothing
    e, last, events = weak_tag_leaves("enforce", back_after=5)
    assert lefts(events, "W") == []
    assert e.diagnostics()["rssi_hold_saved_total"] == 1


def test_rssi_shadow_only_counts():
    _, _, off = weak_tag_leaves("off", back_after=5)
    e, _, shadow = weak_tag_leaves("shadow", back_after=5)
    assert [(t, ev.kind, ev.epc) for t, ev in shadow] == [
        (t, ev.kind, ev.epc) for t, ev in off
    ]
    d = e.diagnostics()
    assert d["rssi_would_hold_weak_total"] == 1 and d["rssi_hold_saved_total"] == 1


def test_strong_abrupt_stop_keeps_its_timing_and_a_fade_is_held():
    e, clock = engine14(rssi_mode="enforce")
    run_rssi(e, clock, 10, {"S": STRONG, "W": WEAK})
    last = clock.t
    events = run_rssi(e, clock, 20, {"W": WEAK})
    assert last + 1.5 < lefts(events, "S")[0] <= last + 1.6
    assert e.diagnostics()["rssi_abrupt_total"] == 1
    e, clock = engine14(rssi_mode="enforce")
    run_rssi(e, clock, 10, {"S": STRONG, "W": WEAK})
    run_rssi(e, clock, 10.15, {"S": STRONG - 8, "W": WEAK})  # fading, then gone
    last = clock.t
    events = run_rssi(e, clock, 30, {"W": WEAK})
    assert last + 14.5 < lefts(events, "S")[0] <= last + 14.55
    assert e.diagnostics()["rssi_holds_fade_total"] == 1


def test_handling_is_counted_once_per_bout():
    e, clock = engine14(rssi_mode="shadow")
    run_rssi(e, clock, 10, {"S": STRONG})
    run_rssi(e, clock, 11, {"S": [STRONG, STRONG - 10]})  # swinging for 1 s
    run_rssi(e, clock, 12, {"S": STRONG})
    assert e.diagnostics()["rssi_handling_total"] == 1
    assert e.diagnostics().get("left_total", 0) == 0


# ---- Select confirm (RFID_SELECT_CONFIRM_MODE) ----


def confirm_engine(mode="enforce", confirmer=True, **kw):
    e, clock = engine14(confirm_mode=mode, **kw)
    e.confirmer = confirmer
    return e, clock


def gone_until_request(e, clock, epcs=("T",), keep=()):
    run_rssi(e, clock, 10, {x: STRONG for x in [*epcs, *keep]})
    last = clock.t
    while e.next_confirm() is None and clock.t < last + 20:
        run_rssi(e, clock, clock.t + 0.05, {x: STRONG for x in keep})
    return last


def test_confirm_defers_in_enforce_and_a_read_cancels():
    e, clock = confirm_engine()
    last = gone_until_request(e, clock)
    assert last + 1.5 <= clock.t <= last + 1.6  # at the 1.5 s deadline
    events = run_rssi(e, clock, last + 2.5, {})
    assert events == []  # deferred while the re-query runs
    e.confirm_result("T", True, STRONG, clock.t - 1.0, clock.t - 0.1)
    events = run_rssi(e, clock, last + 3.0, {})
    assert events == [] and e._tags["T"].state == "present"
    assert e.diagnostics()["confirm_cancelled_total"] == 1


def test_confirm_silence_lets_the_departure_go():
    e, clock = confirm_engine()
    last = gone_until_request(e, clock)
    e.confirm_result("T", False, None, clock.t, clock.t + 1)
    events = run_rssi(e, clock, last + 3, {})
    (t,) = lefts(events, "T")
    assert t <= last + 1.75
    d = e.diagnostics()
    assert d["confirm_confirmed_total"] == 1
    assert d["left_verified_absence_total"] == 1


def test_confirm_weak_read_does_not_cancel():
    e, clock = confirm_engine()
    last = gone_until_request(e, clock)
    e.confirm_result("T", True, STRONG - 15, clock.t, clock.t + 1)  # carried off
    assert lefts(run_rssi(e, clock, last + 3, {}), "T")
    assert e.diagnostics()["confirm_weak_read_total"] == 1


def test_confirm_without_result_times_out_at_the_cap():
    e, clock = confirm_engine()
    last = gone_until_request(e, clock)
    (t,) = lefts(run_rssi(e, clock, last + 20, {}), "T")
    assert last + 14.5 < t <= last + 14.55
    assert e.diagnostics()["confirm_timeout_total"] == 1


def test_no_confirmer_no_defer_and_shadow_only_counts():
    e, clock = confirm_engine(confirmer=False)
    run_rssi(e, clock, 10, {"T": STRONG})
    assert lefts(run_rssi(e, clock, 12, {}), "T")[0] <= 11.6
    assert e.next_confirm() is None
    e, clock = confirm_engine("shadow")
    last = gone_until_request(e, clock)
    assert lefts(run_rssi(e, clock, last + 2, {}), "T")  # left as today
    e.confirm_result("T", True, STRONG, clock.t, clock.t + 1)
    run_rssi(e, clock, last + 2.5, {})
    assert e.diagnostics()["confirm_would_cancel_total"] == 1
    assert e._tags["T"].state == "missing"


def test_confirm_order_refusal_and_stale_results():
    e, clock = confirm_engine()
    run_rssi(e, clock, 10, {"A": STRONG, "B": STRONG, "K": STRONG})
    run_rssi(e, clock, 10.5, {"B": STRONG, "K": STRONG})  # A gone first
    run_rssi(e, clock, 12.5, {"K": STRONG})  # then B; K stays
    assert e.next_confirm() == "A"
    assert e.next_confirm() == "B"
    assert e.next_confirm() is None  # both handed out
    # K missed a few rounds: its deadline falls inside the next re-query
    e, clock = confirm_engine()
    run_rssi(e, clock, 10, {"A": STRONG, "K": STRONG})
    run_rssi(e, clock, 11.4, {"K": STRONG})
    run_rssi(e, clock, 11.7, {})
    assert e.next_confirm() is None
    assert e.diagnostics()["confirm_skipped_cap_total"] == 1
    # a result for a request that no longer exists is ignored
    e, clock = confirm_engine()
    gone_until_request(e, clock)
    run_rssi(e, clock, clock.t + 0.1, {"T": STRONG})  # read normally: dropped
    e.confirm_result("T", False, None, clock.t, clock.t + 1)
    assert run_rssi(e, clock, clock.t + 0.5, {"T": STRONG}) == []
    assert e.diagnostics()["confirm_stale_total"] == 1


def test_reader_pause_shifts_last_seen_of_the_tags_only_it_covers():
    e, clock = engine()
    run(e, clock, 10, ["T1"])
    clock.t = 13.0  # no rounds for 3 s (reconnect): the reader was not looking
    assert e.update([]) == []
    assert e.diagnostics()["blind_shift_total"] == 1
    events = run(e, clock, 16, [])
    ((t, ev),) = [x for x in events if x[1].kind == "left"]
    assert 14.4 < t <= 14.6  # 1.5 s of looking after the pause


def test_quiet_tag_returns_on_one_read_and_the_flag_is_used_once():
    e, clock = engine()
    run(e, clock, 10, ["T1"])
    run(e, clock, 13, [])  # left
    e.set_quiet("T1", True)
    clock.t = 13.05
    assert kinds([(0, ev) for ev in e.update(["T1"])]) == [("back", "T1")]
    run(e, clock, 16, [])  # left again, flag gone: one read still returns
    clock.t = 16.05
    assert kinds([(0, ev) for ev in e.update(["T1"])]) == [("back", "T1")]
    e.set_quiet("GHOST", False)  # unknown epc: no-op
    e.set_quiet("T2", True)
    e.reset()
    assert e._quiet == set()  # reset clears the flags


def test_prune_drops_stale_unregistered_absent_tags():
    e, clock = engine()
    run(e, clock, 1.0, ["A", "B"])
    run(e, clock, 20.0, [], step=1.0)  # both missing
    clock.t = 25 * 3600.0
    e.update([])
    e.prune({"B"}, 24 * 3600.0)
    assert set(e._tags) == {"B"}


def test_wall_clock_jump_does_not_expire_a_fresh_gap():
    wall = [1e9]
    clock = Clock()
    e = AdaptivePresence(1.5, 4.5, clock=clock, utc=lambda: wall[0])
    run(e, clock, 5, ["T1"])
    run(e, clock, 5.6, [])
    run(e, clock, 8, ["T1"])
    before = e.limit_for("T1")
    assert e.profiles()["T1"]["gaps"]
    wall[0] += 86400 * 30  # NTP sync after boot
    assert e.limit_for("T1") == before
    assert e.profiles()["T1"]["gaps"][0][1] >= 1e9 + 86400 * 30 - 10
