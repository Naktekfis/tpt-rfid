import json

from scripts.rfid_presence_replay import main


def write(path, lines):
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n")


def round_(t, epcs, reader=0, accepted=True):
    return {
        "type": "round",
        "t0": t - 0.05,
        "t1": t,
        "reader": reader,
        "complete": True,
        "valid": True,
        "accepted": accepted,
        "epcs": epcs,
    }


def test_replay_counts_departures_per_variant_and_skips_rejected_rounds(tmp_path):
    rec = tmp_path / "sesi.jsonl"
    rounds = [round_(t / 10, ["T1"]) for t in range(0, 20)]  # 0..1.9 s seen
    rounds += [round_(2.0 + t / 10, [], accepted=False) for t in range(0, 40)]
    rounds += [round_(6.0, []), round_(6.1, ["T1"]), round_(6.2, ["T1"])]
    write(
        rec,
        [
            {"type": "header", "recorder_version": 2, "readers": [{}]},
            *rounds,
            {"type": "marker", "t": 3.0, "text": "angkat"},
        ],
    )
    out = tmp_path / "report.json"
    assert (
        main(
            [
                str(rec),
                "--variant",
                "short=1.5:1.5",
                "--variant",
                "long=5:5",
                "--output",
                str(out),
            ]
        )
        == 0
    )
    report = json.loads(out.read_text())
    # rejected rounds are no evidence: the gap 1.9 -> 6.0 is judged at 6.0 only
    assert report["variants"]["short"]["left_total"] == 1
    assert report["variants"]["short"]["back_total"] == 1
    assert report["variants"]["long"]["left_total"] == 0
    assert report["observations"]["readers"]["0"]["accepted"] == 23
    assert report["markers"][0]["text"] == "angkat"
    assert report["caveats"] == []


def test_replay_reads_old_files_with_a_caveat(tmp_path):
    rec = tmp_path / "old.jsonl"
    old = {
        "type": "round",
        "t1": 1.0,
        "reader": 0,
        "complete": True,
        "valid": True,
        "epcs": ["T1"],
    }
    write(rec, [{"type": "header", "scan_mode": "simultaneous"}, old])
    out = tmp_path / "r.json"
    main([str(rec), "--output", str(out)])
    report = json.loads(out.read_text())
    assert report["observations"]["readers"]["0"]["accepted"] == 1
    assert any("recorder_version" in c for c in report["caveats"])


def test_replay_runs_the_v2_engine_beside_legacy(tmp_path):
    rec = tmp_path / "sesi.jsonl"
    rounds = [round_(t / 20, ["T1"]) for t in range(1, 200)]  # 10 s seen
    rounds += [round_(10 + t / 20, []) for t in range(1, 80)]  # 4 s gone
    write(rec, [{"type": "header", "recorder_version": 2, "readers": [{}]}, *rounds])
    out = tmp_path / "r.json"
    main(
        [
            str(rec),
            "--variant",
            "old=1.5:4.5",
            "--variant",
            "new=v2:1.5:4.5",
            "--output",
            str(out),
        ]
    )
    variants = json.loads(out.read_text())["variants"]
    assert variants["old"]["left_total"] == variants["new"]["left_total"] == 1
    assert variants["new"]["engine"] == "v2"


def test_replay_gate_holds_quiet_departures(tmp_path):
    rec = tmp_path / "sesi.jsonl"
    rounds = [round_(t / 20, ["T1", "T2"]) for t in range(1, 200)]  # 10 s seen
    rounds += [round_(10 + t / 20, ["T2"]) for t in range(1, 200)]  # T1 gone
    rounds += [round_(20 + t / 20, ["T1", "T2"]) for t in range(1, 40)]  # T1 back
    activity = [
        {
            "type": "activity",
            "t": t / 5,
            "reach": 0.0,
            "approach": 0.0,
            "active": False,
            "flags": [],
        }
        for t in range(0, 110)
    ]
    write(
        rec,
        [
            {"type": "header", "recorder_version": 2, "readers": [{}]},
            *rounds,
            *activity,
            {"type": "event", "kind": "marker", "t": 9.0, "text": "angkat"},
            {"type": "event", "kind": "label", "t": 9.0, "label": "x"},
        ],
    )
    out = tmp_path / "r.json"
    main([str(rec), "--variant", "new=v2:1.5:4.5", "--gate", "--output", str(out)])
    report = json.loads(out.read_text())
    gate = report["variants"]["new"]["gate"]
    assert gate["left_total"] == 1 and gate["suppressed"] == 1
    assert gate["suppressed_back"] == 1 and gate["late_alarms"] == 0
    assert gate["markers"] == [
        {"t": 9.0, "text": "angkat", "verdict": "quiet", "activity": False}
    ]
    assert all(m.get("type") != "activity" for m in report["markers"])


def test_replay_rssi_variant_and_confirm_lines(tmp_path):
    rounds = []
    for t in range(1, 200):  # 10 s: S strong, W just above the floor
        line = round_(t / 20, ["S", "W"])
        line["rssi"] = {"S": -45, "W": -66}
        rounds.append(line)
    for t in range(1, 100):  # W gone for 5 s
        line = round_(10 + t / 20, ["S"])
        line["rssi"] = {"S": -45}
        rounds.append(line)
    confirm = {"type": "confirm", "t0": 11, "t1": 12, "epc": "W", "seen": False}
    rec = tmp_path / "sesi.jsonl"
    write(
        rec,
        [{"type": "header", "recorder_version": 3, "readers": [{}]}, *rounds, confirm],
    )
    out = tmp_path / "r.json"
    args = ["--variant", "plain=v2:1.5:4.5", "--variant", "rssi=v2:1.5:4.5:rssi"]
    main([str(rec), *args, "--output", str(out)])
    report = json.loads(out.read_text())
    assert report["markers"] == []  # a confirm line is not a marker
    plain, rssi = report["variants"]["plain"], report["variants"]["rssi"]
    assert plain["left_total"] == rssi["left_total"] == 1
    assert rssi["rssi_mode"] == "enforce"
    # held to the cap (4.5 s here) instead of the 1.5 s deadline
    assert rssi["timeline"][0]["t"] - plain["timeline"][0]["t"] > 2.5
    # the same file without rssi: the rssi variant is the plain one
    for line in rounds:
        line.pop("rssi")
    write(rec, [{"type": "header", "recorder_version": 2, "readers": [{}]}, *rounds])
    main([str(rec), *args, "--output", str(out)])
    variants = json.loads(out.read_text())["variants"]
    assert variants["plain"]["timeline"] == variants["rssi"]["timeline"]
