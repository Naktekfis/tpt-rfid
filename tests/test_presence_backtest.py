from __future__ import annotations

import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "presence_backtest",
    Path(__file__).resolve().parents[1] / "scripts/presence_backtest.py",
)
bt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bt)


def test_backtest_counts_and_bounds(tmp_path):
    (tmp_path / "tools.csv").write_text(
        "id,name,unit_no,status\n1,Obeng,1,ok\n2,Tang,1,ok\n"
    )
    (tmp_path / "alarm_events.csv").write_text(
        "id,tool_id,started_at,ended_at,ended_by\n"
        "1,1,2026-12-19 03:00:05,,\n"  # 10:00:05 WIB, 5 s after start
        "2,1,2026-12-19 04:00:00,,\n"  # gate quiet
        "3,2,2026-12-19 05:00:00.250,,\n"  # real
    )
    (tmp_path / "journal.txt").write_text(
        "2026-12-19T10:00:00+0700 jetson systemd[1]: Started tpt-rfid.\n"
        "2026-12-19T10:00:01+0700 jetson app[1]: Rack gate: x\n"
    )
    gate = [
        {"tool_id": 1, "verdict": "activity", "outcome": "alarm", "outcome_at": 1,
         "mode": "enforce", "decided_at": 1},
        {"tool_id": 1, "verdict": "quiet", "outcome": "timeout", "outcome_at": 2,
         "mode": "shadow", "decided_at": 2},
        {"tool_id": 1, "verdict": "quiet", "outcome": "timeout", "outcome_at": 2,
         "mode": "shadow", "decided_at": 2},  # duplicate line
        {"tool_id": 1, "verdict": "quiet", "outcome": "cleared", "outcome_at": 2.5,
         "mode": "shadow", "decided_at": 2.5},  # no alarm
        {"tool_id": 2, "verdict": "unknown", "outcome": "alarm", "outcome_at": 3,
         "mode": "enforce", "decided_at": 3},
        {"tool_id": 2, "verdict": "quiet", "outcome": "back", "outcome_at": 4,
         "mode": "enforce", "decided_at": 4},  # held then returned: no alarm
    ]
    (tmp_path / "rack_gate.jsonl").write_text("\n".join(json.dumps(g) for g in gate))
    r = bt.backtest(tmp_path)
    assert r["episodes"] == 3
    assert r["per_unit"] == {"Obeng #1": 2, "Tang #1": 1}
    assert r["per_hour_wib"] == {"10": 1, "11": 1, "12": 1}
    assert r["near_service_start"] == 1
    assert r["removed_lower"] == 1  # episode 2
    assert r["removed_upper"] == 2
