#!/usr/bin/env python3
"""
Replay a UHF recording (instance/uhf_recordings/*.jsonl) through the presence
monitor offline: no serial port, no database, no app import. The clock is each
round's own t1, so results do not depend on how fast the replay runs.

    .venv/bin/python scripts/rfid_presence_replay.py sesi-....jsonl \
        [--variant legacy=1.5:4.5 --variant v2=v2:1.5:4.5] [--output report.json]

A variant is name=missing_after:max_missing_after (s), legacy PresenceMonitor,
or name=v2:missing_after:max_missing_after for AdaptivePresence (fresh, no
saved profile: it learns along the file, as on a new device); append :rssi
for RFID_RSSI_MODE=enforce (needs round "rssi", recorder_version 3). Select
confirm lines are not replayed: they only exist where a confirm already ran. Only accepted rounds
feed presence (files before recorder_version 2: complete and valid). Each
"left" on a tag that was never physically moved is a false departure; read it
against the file's markers, which are human timestamps, not ground truth.
Replay judges decisions on the same observations; it cannot show what another
scheduler or RF setting would have read.

--gate (needs "activity" lines, recorded while RACK_GATE_MODE is not off):
each v2 "left" is judged by the camera rack gate as in enforce mode (verdict
over [last_seen - 5 s, left], quiet = hold up to --hold s after last_seen),
and every marker gets the verdict of [t - 5 s, t + 5 s].
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import defaultdict
from typing import Dict, List

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.presence import PresenceMonitor  # noqa: E402
from utils.presence_v2 import AdaptivePresence  # noqa: E402
from utils.rack_activity import SAMPLE_HZ, WINDOW_BEFORE, verdict  # noqa: E402


def load(path: str):
    header, rounds, markers, activity = None, [], [], []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            try:
                item = json.loads(line)
            except ValueError:
                print("line {}: not JSON, skipped".format(number), file=sys.stderr)
                continue
            kind = item.get("type")
            if kind == "header":
                header = item
            elif kind == "round":
                rounds.append(item)
            elif kind == "activity":
                activity.append(item)
            elif kind not in ("footer", "reader", "layout", "confirm"):
                markers.append(item)
    return header or {}, rounds, markers, activity


def accepted(item: dict, versioned: bool) -> bool:
    if versioned:
        return bool(item.get("accepted"))
    return bool(item.get("complete")) and bool(item.get("valid"))


def pct(values: List[float], q: float):
    if not values:
        return None
    values = sorted(values)
    return round(values[min(len(values) - 1, math.ceil(q * len(values)) - 1)], 3)


def replay(
    rounds: List[dict],
    versioned: bool,
    missing_after: float,
    ceiling: float,
    engine: str = "legacy",
    rssi_mode: str = "off",
):
    clock = {"t": 0.0}
    if engine == "v2":
        # utc follows the recording too, so the gap TTL ages with the file
        monitor = AdaptivePresence(
            missing_after,
            ceiling,
            clock=lambda: clock["t"],
            utc=lambda: clock["t"],
            rssi_mode=rssi_mode,
        )
    else:
        monitor = PresenceMonitor(
            missing_after, clock=lambda: clock["t"], max_missing_after=ceiling
        )
    events: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    timeline = []
    last_read: Dict[str, float] = {}
    for item in sorted(rounds, key=lambda r: r.get("t1", 0.0)):
        if not accepted(item, versioned):
            continue
        clock["t"] = item["t1"]
        args = [item.get("epcs") or [], item.get("reader", 0)]
        if engine == "v2":
            args.append(item.get("rssi"))  # None in older files: same as before
        for event in monitor.update(*args):
            events[event.epc][event.kind] += 1
            if event.kind in ("left", "back"):
                entry = {"t": round(event.at, 3), "kind": event.kind, "epc": event.epc}
                if event.kind == "left":
                    entry["last_seen"] = last_read.get(event.epc, event.at)
                timeline.append(entry)
        for epc in item.get("epcs") or []:
            last_read[epc] = item["t1"]
    return {
        "engine": engine,
        "missing_after_s": missing_after,
        "max_missing_after_s": ceiling,
        "rssi_mode": rssi_mode,
        "left_total": sum(e["left"] for e in events.values()),
        "back_total": sum(e["back"] for e in events.values()),
        "per_tag": {epc: dict(kinds) for epc, kinds in sorted(events.items())},
        "timeline": timeline,
    }


def gate_report(
    timeline: List[dict], activity: List[dict], markers: List[dict], hold: float
) -> dict:
    """The rack gate in enforce mode over one variant's departures."""
    step = 1.0 / SAMPLE_HZ
    out = {
        "left_total": 0,
        "suppressed": 0,
        "suppressed_back": 0,
        "late_alarms": 0,
        "immediate_alarms": 0,
        "unknown": 0,
        "decisions": [],
    }
    for index, left in enumerate(timeline):
        if left["kind"] != "left":
            continue
        out["left_total"] += 1
        start = left["last_seen"] - WINDOW_BEFORE
        kind, reason, stats = verdict(activity, start, left["t"])
        decision = {
            "t": left["t"],
            "epc": left["epc"],
            "verdict": kind,
            "reason": reason,
        }
        decision.update(stats)
        out["decisions"].append(decision)
        if kind != "quiet":
            out["immediate_alarms"] += 1
            out["unknown"] += kind == "unknown"
            continue
        out["suppressed"] += 1
        due = left["last_seen"] + hold
        back = next(
            (
                e["t"]
                for e in timeline[index + 1 :]
                if e["epc"] == left["epc"] and e["kind"] == "back"
            ),
            None,
        )
        end = min(due, back) if back is not None else due
        t, outcome = left["t"], None
        while outcome is None:
            t = min(end, t + step)
            if verdict(activity, start, t)[0] != "quiet":
                outcome = "late_alarm"
            elif t >= end:
                outcome = "back" if back is not None and back <= due else "late_alarm"
        decision.update(outcome=outcome, outcome_t=round(t, 3))
        if outcome == "back":
            out["suppressed_back"] += 1
        else:
            out["late_alarms"] += 1
    out["markers"] = []
    for marker in markers:
        t = marker.get("t")
        # event lines also carry label/layout changes; only markers count
        if marker.get("kind", "marker") == "marker" and isinstance(t, (int, float)):
            kind = verdict(activity, t - WINDOW_BEFORE, t + WINDOW_BEFORE)[0]
            out["markers"].append(
                {
                    "t": t,
                    "text": marker.get("text"),
                    "verdict": kind,
                    "activity": kind == "activity",
                }
            )
    return out


def observations(rounds: List[dict], versioned: bool, readers: int) -> dict:
    per_reader = defaultdict(lambda: {"rounds": 0, "accepted": 0})
    last: Dict[str, float] = {}
    gaps: Dict[str, List[float]] = defaultdict(list)
    hits: Dict[str, List[int]] = defaultdict(lambda: [0] * max(readers, 1))
    for item in sorted(rounds, key=lambda r: r.get("t1", 0.0)):
        stats = per_reader[item.get("reader", 0)]
        stats["rounds"] += 1
        if not accepted(item, versioned):
            continue
        stats["accepted"] += 1
        for epc in set(item.get("epcs") or []):
            if epc in last:
                gaps[epc].append(item["t1"] - last[epc])
            last[epc] = item["t1"]
            reader = item.get("reader", 0)
            if reader < len(hits[epc]):
                hits[epc][reader] += 1
    tags = {}
    for epc in sorted(set(gaps) | set(hits)):
        g = gaps.get(epc, [])
        tags[epc] = {
            # hit fraction: hits / accepted rounds of that reader
            "hit_fraction": [
                round(n / per_reader[r]["accepted"], 3)
                if per_reader[r]["accepted"]
                else None
                for r, n in enumerate(hits[epc])
            ],
            "gap_p50_s": pct(g, 0.5),
            "gap_p95_s": pct(g, 0.95),
            "gap_p99_s": pct(g, 0.99),
            "gap_max_s": round(max(g), 3) if g else None,
        }
    return {"readers": dict(per_reader), "tags": tags}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("recording")
    parser.add_argument("--variant", action="append", default=[])
    parser.add_argument("--output")
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--hold", type=float, default=60.0)
    args = parser.parse_args(argv)
    header, rounds, markers, activity = load(args.recording)
    versioned = header.get("recorder_version", 1) >= 2
    caveats = []
    if not versioned:
        caveats.append(
            "recorder_version < 2: scan_mode in the header is not the mode that "
            "ran; accepted is inferred from complete+valid"
        )
    if not markers:
        caveats.append("no markers: no physical reference for removals")
    variants = {}
    for spec in args.variant or ["legacy=1.5:4.5"]:
        name, _, values = spec.partition("=")
        engine, rssi_mode = "legacy", "off"
        if values.startswith("v2:"):
            engine, values = "v2", values[3:]
            if values.endswith(":rssi"):
                rssi_mode, values = "enforce", values[: -len(":rssi")]
        low, _, high = values.partition(":")
        variants[name] = replay(
            rounds, versioned, float(low), float(high or low), engine, rssi_mode
        )
        if args.gate and engine == "v2":
            variants[name]["gate"] = gate_report(
                variants[name]["timeline"], activity, markers, args.hold
            )
    if args.gate and not activity:
        caveats.append("--gate: no activity lines, every verdict is unknown")
    if args.gate and not any("gate" in v for v in variants.values()):
        caveats.append("--gate: only v2 variants are gated")
    report = {
        "file": os.path.basename(args.recording),
        "label": header.get("label"),
        "scan_mode": header.get("scan_mode"),
        "recorder_version": header.get("recorder_version", 1),
        "caveats": caveats,
        "observations": observations(
            rounds, versioned, len(header.get("readers") or [])
        ),
        "markers": markers,
        "variants": variants,
    }
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
