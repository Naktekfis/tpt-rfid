#!/usr/bin/env python3
"""
Replay a UHF recording (instance/uhf_recordings/*.jsonl) through the presence
monitor offline: no serial port, no database, no app import. The clock is each
round's own t1, so results do not depend on how fast the replay runs.

    .venv/bin/python scripts/rfid_presence_replay.py sesi-....jsonl \
        [--variant legacy=1.5:4.5 --variant v2=v2:1.5:4.5] [--output report.json]

A variant is name=missing_after:max_missing_after (s), legacy PresenceMonitor,
or name=v2:missing_after:max_missing_after for AdaptivePresence (fresh, no
saved profile: it learns along the file, as on a new device). Only accepted rounds
feed presence (files before recorder_version 2: complete and valid). Each
"left" on a tag that was never physically moved is a false departure; read it
against the file's markers, which are human timestamps, not ground truth.
Replay judges decisions on the same observations; it cannot show what another
scheduler or RF setting would have read.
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


def load(path: str):
    header, rounds, markers = None, [], []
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
            elif kind not in ("footer", "reader", "layout"):
                markers.append(item)
    return header or {}, rounds, markers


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
):
    clock = {"t": 0.0}
    if engine == "v2":
        # utc follows the recording too, so the gap TTL ages with the file
        monitor = AdaptivePresence(
            missing_after, ceiling, clock=lambda: clock["t"], utc=lambda: clock["t"]
        )
    else:
        monitor = PresenceMonitor(
            missing_after, clock=lambda: clock["t"], max_missing_after=ceiling
        )
    events: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    timeline = []
    for item in sorted(rounds, key=lambda r: r.get("t1", 0.0)):
        if not accepted(item, versioned):
            continue
        clock["t"] = item["t1"]
        for event in monitor.update(item.get("epcs") or [], item.get("reader", 0)):
            events[event.epc][event.kind] += 1
            if event.kind in ("left", "back"):
                timeline.append(
                    {"t": round(event.at, 3), "kind": event.kind, "epc": event.epc}
                )
    return {
        "engine": engine,
        "missing_after_s": missing_after,
        "max_missing_after_s": ceiling,
        "left_total": sum(e["left"] for e in events.values()),
        "back_total": sum(e["back"] for e in events.values()),
        "per_tag": {epc: dict(kinds) for epc, kinds in sorted(events.items())},
        "timeline": timeline,
    }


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
    args = parser.parse_args(argv)
    header, rounds, markers = load(args.recording)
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
        engine = "legacy"
        if values.startswith("v2:"):
            engine, values = "v2", values[3:]
        low, _, high = values.partition(":")
        variants[name] = replay(
            rounds, versioned, float(low), float(high or low), engine
        )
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
