"""
Backtest "Diambil tanpa izin" episodes against a read-only Jetson export
(scripts/jetson_export_flaky.sh): when do false episodes happen, and how many
would the rack gate or a service-start grace have removed?

  .venv/bin/python scripts/presence_backtest.py EXPORT_DIR [--near 20] [--json FILE]

EXPORT_DIR holds alarm_events.csv (id,tool_id,started_at,ended_at,ended_by; UTC),
tools.csv (id,name,unit_no,status), rack_gate.jsonl and journal.txt
(journalctl -o short-iso, so lines start with 2026-12-19T10:00:00+0700).

Episodes per unit and per hour (WIB), episodes within --near seconds after a
service start (journal "Started"), and episodes whose gate verdict was quiet.
Lower bound of false episodes removed = quiet-gate episodes; upper bound adds the
ones near a service start.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List

WIB = timezone(timedelta(hours=7))
JOURNAL_TIME = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)([+-]\d{4})")


def parse_db_time(text: str) -> datetime:
    text = text.strip().replace("T", " ")
    fmt = "%Y-%m-%d %H:%M:%S.%f" if "." in text else "%Y-%m-%d %H:%M:%S"
    return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)


def read_csv(path: Path) -> List[dict]:
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def service_starts(journal: Path) -> List[datetime]:
    out = []
    for line in journal.read_text(errors="replace").splitlines():
        m = JOURNAL_TIME.match(line)
        if m and "Started" in line:
            out.append(datetime.strptime("".join(m.groups()), "%Y-%m-%dT%H:%M:%S%z"))
    return sorted(out)


def gate_records(path: Path) -> Dict[str, List[dict]]:
    """Gate records that stood for an alarm, per tool id, oldest first."""
    out: Dict[str, List[dict]] = {}
    seen = set()
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        outcome = rec.get("outcome")
        if rec.get("mode") == "enforce":
            ok = outcome in ("alarm", "activity", "unknown")
        else:  # shadow: the alarm went off whatever the gate said, but "cleared"
            ok = outcome is not None and outcome != "cleared"
        key = (rec.get("tool_id"), rec.get("decided_at"))
        if ok and key not in seen:
            seen.add(key)
            out.setdefault(str(rec.get("tool_id")), []).append(rec)
    for recs in out.values():
        recs.sort(key=lambda r: r.get("outcome_at", 0))
    return out


def backtest(export: Path, near: float = 20.0) -> dict:
    tools = {r["id"]: r for r in read_csv(export / "tools.csv")}
    alarms = read_csv(export / "alarm_events.csv")
    for a in alarms:
        a["_t"] = parse_db_time(a["started_at"])
    alarms.sort(key=lambda a: a["_t"])
    starts = (
        service_starts(export / "journal.txt")
        if (export / "journal.txt").exists()
        else []
    )
    gates = gate_records(export / "rack_gate.jsonl")

    # shortcut: gate times are monotonic, not wall clock, so pair per tool by order
    # (newest alarm with newest gate record); upgrade when the gate log gets a wall time
    verdict: Dict[str, str] = {}
    by_tool: Dict[str, List[dict]] = {}
    for a in alarms:
        by_tool.setdefault(a["tool_id"], []).append(a)
    for tool_id, eps in by_tool.items():
        recs = gates.get(tool_id, [])
        for ep, rec in zip(reversed(eps), reversed(recs)):
            verdict[ep["id"]] = rec.get("verdict", "")

    per_unit: Counter = Counter()
    per_hour: Counter = Counter()
    near_ids, quiet_ids = set(), set()
    for a in alarms:
        t = tools.get(a["tool_id"], {})
        per_unit[
            "{} #{}".format(t.get("name", a["tool_id"]), t.get("unit_no", "?"))
        ] += 1
        per_hour[a["_t"].astimezone(WIB).strftime("%H")] += 1
        if any(0 <= (a["_t"] - s).total_seconds() <= near for s in starts):
            near_ids.add(a["id"])
        if verdict.get(a["id"]) == "quiet":
            quiet_ids.add(a["id"])
    return {
        "episodes": len(alarms),
        "per_unit": dict(per_unit.most_common()),
        "per_hour_wib": dict(sorted(per_hour.items())),
        "service_starts": len(starts),
        "near_service_start": len(near_ids),
        "gate_quiet": len(quiet_ids),
        "gate_paired": len(verdict),
        "removed_lower": len(quiet_ids),
        "removed_upper": len(quiet_ids | near_ids),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("export", type=Path)
    parser.add_argument(
        "--near", type=float, default=20.0, help="s after a service start"
    )
    parser.add_argument("--json", help="write the result to this file")
    args = parser.parse_args()
    result = backtest(args.export, args.near)
    print(json.dumps(result, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
