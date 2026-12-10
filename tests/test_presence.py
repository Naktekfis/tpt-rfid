import pytest

from utils.presence import PresenceMonitor


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def kinds(events):
    return [(e.kind, e.epc) for e in events]


def make():
    clock = Clock()
    return PresenceMonitor(missing_after=5.0, clock=clock), clock


def test_first_sighting_is_new_once():
    m, clock = make()
    assert kinds(m.update(["A"])) == [("new", "A")]
    clock.t = 1
    assert m.update(["A"]) == []


def test_empty_boot_round_reports_nothing():
    m, clock = make()
    assert m.update([]) == []
    clock.t = 100
    assert m.update([]) == []


def test_left_after_missing_after_and_only_once():
    m, clock = make()
    m.update(["A", "B"])
    clock.t = 5
    assert m.update(["B"]) == []  # exactly missing_after: not yet
    clock.t = 5.1
    assert kinds(m.update(["B"])) == [("left", "A")]
    clock.t = 20
    assert m.update(["B"]) == []
    assert m.snapshot()["A"]["state"] == "missing"
    assert m.snapshot()["B"]["state"] == "present"


def test_empty_rounds_advance_time():
    m, clock = make()
    m.update(["A"])
    clock.t = 6
    assert kinds(m.update([])) == [("left", "A")]


def test_back_after_missing():
    m, clock = make()
    m.update(["A"])
    clock.t = 10
    m.update([])
    clock.t = 11
    assert m.update(["A"]) == []  # one read: not back yet
    clock.t = 11.1
    assert kinds(m.update(["A"])) == [("back", "A")]
    assert m.snapshot()["A"] == {"state": "present", "last_seen": 11.1, "limit": 5.0}


def test_one_stray_read_is_not_back():
    m, clock = make()
    m.update(["A"])
    clock.t = 10
    m.update([])
    for t in (11, 11.1, 11.2):  # one read, then misses
        clock.t = t
        assert m.update(["A"] if t == 11 else []) == []
    clock.t = 12.5  # more than 1 s later: starts afresh
    assert m.update(["A"]) == []
    clock.t = 12.6  # second read within 1 s, whichever reader
    assert kinds(m.update(["B", "A"], source=1)) == [("back", "A"), ("new", "B")]


def test_weak_tag_comes_back_despite_missed_rounds():
    m, clock = make()
    m.update(["A"])
    clock.t = 10
    m.update([])  # left
    for i in range(1, 9):  # read in only 2 of 8 rounds, 0.8 s apart
        clock.t = 11 + i * 0.1
        events = m.update(["A"] if i in (1, 8) else [])
    assert kinds(events) == [("back", "A")]


def test_deadline_learns_miss_bursts_up_to_ceiling():
    clock = Clock()
    m = PresenceMonitor(missing_after=1.5, clock=clock, max_missing_after=4.5)
    m.update(["A"])
    assert m.limit_for("A") == (1.5, False)
    clock.t = 1.4  # 1.4 s gap: a burst, the deadline becomes 2.1 s
    m.update(["A"])
    assert m.limit_for("A") == (pytest.approx(2.1), False)
    clock.t = 3.4  # 2.0 s gap no longer leaves
    assert m.update([]) == []
    m.update(["A"])
    assert m.limit_for("A") == (pytest.approx(3.0), False)
    clock.t = 7.4  # 4 s gap: deadline capped at 4.5 s, tag unreliable
    assert m.update(["A"]) == []
    assert m.limit_for("A") == (4.5, True)
    clock.t = 12.0  # beyond the ceiling it still leaves
    assert kinds(m.update([])) == [("left", "A")]
    restored = PresenceMonitor(1.5, clock=clock, max_missing_after=4.5)
    restored.load_profiles(m.profiles())
    assert restored.limit_for("A") == (4.5, True)
    assert m.limit_for("B") == (1.5, False)


def test_silent_reader_is_no_evidence_then_its_tags_are_lost():
    m, clock = make()  # missing_after 5 s
    m.update(["A"], source=0)
    m.update(["B"], source=1)
    for t in range(1, 30):  # reader 1 stops; reader 0 keeps reading A
        clock.t = t
        assert m.update(["A"], source=0) == []
    clock.t = 31  # reader 1 silent > 30 s: B is unknown, not missing
    assert kinds(m.update(["A"], source=0)) == [("lost", "B")]
    assert "B" not in m.snapshot()
    clock.t = 32  # reader 1 back: B is new again
    assert kinds(m.update(["B"], source=1)) == [("new", "B")]


def test_tag_seen_by_both_readers_leaves_when_both_have_looked():
    m, clock = make()
    m.update(["A"], source=0)
    m.update(["A"], source=1)
    clock.t = 6
    assert m.update([], source=0) == []  # reader 1 has not looked yet
    clock.t = 6.1
    assert kinds(m.update([], source=1)) == [("left", "A")]


def test_short_gap_is_not_left():
    m, clock = make()
    m.update(["A"])
    clock.t = 3
    assert m.update([]) == []
    clock.t = 4
    assert m.update(["A"]) == []


def test_duplicate_epcs_in_round():
    m, _ = make()
    assert kinds(m.update(["A", "A"])) == [("new", "A")]


def test_diagnostics_report_threshold_gaps_and_observed_departure_delay():
    monitor, clock = make()
    monitor.update(["PRIVATE_EPC"])
    clock.t = 2
    monitor.update(["PRIVATE_EPC"])
    clock.t = 8
    monitor.update([])
    diagnostics = monitor.diagnostics()
    assert diagnostics["missing_after_s"] == 5
    assert diagnostics["tracked_tags"] == 1
    assert diagnostics["present_tags"] == 0
    assert diagnostics["missing_tags"] == 1
    assert diagnostics["sighting_gap"]["max_ms"] == 2000
    assert diagnostics["departure_delay"]["max_ms"] == 6000
    assert diagnostics["oldest_sighting_age_s"] == 6
    assert "PRIVATE_EPC" not in str(diagnostics)


def test_diagnostic_gap_samples_are_bounded():
    monitor, clock = make()
    for t in range(150):
        clock.t = t
        monitor.update(["PRIVATE_EPC"])
    diagnostics = monitor.diagnostics()
    assert diagnostics["sighting_gap"]["samples"] == 120
    assert diagnostics["sighting_gap"]["mean_ms"] == 1000


def test_ordinary_gaps_do_not_erase_a_learned_fade():
    # Two readers taking turns read a tag every ~0.65 s; a 9 s fade learned
    # earlier must still set the deadline afterwards (2026-12-10 false alarms).
    clock = Clock()
    m = PresenceMonitor(missing_after=1.5, clock=clock, max_missing_after=15)
    m.update(["A"])
    clock.t = 9.0
    m.update(["A"])  # 9 s fade
    for _ in range(200):  # ~2 minutes of normal reads
        clock.t += 0.65
        m.update(["A"])
    limit, _ = m.limit_for("A")
    assert limit > 13
    clock.t += 9.0  # the same fade again does not alarm
    assert m.update([]) == []
