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
