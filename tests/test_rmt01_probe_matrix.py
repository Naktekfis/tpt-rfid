from __future__ import annotations

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "rmt01_probe", Path(__file__).resolve().parents[1] / "scripts/rmt01_probe.py"
)
probe = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(probe)
except ModuleNotFoundError:  # pyserial missing on the dev box
    probe = None

import pytest  # noqa: E402

pytestmark = pytest.mark.skipif(probe is None, reason="pyserial not installed")


def row(pct, gap):
    return {"window_pct": pct, "longest_gap_s": gap}


def test_load_expected_text_and_csv(tmp_path):
    (tmp_path / "a.txt").write_text("# c\nabc1\n\nABC2\n")
    (tmp_path / "b.csv").write_text("name,EPC\nx,abc3\ny,abc4\n")
    assert probe.load_expected(str(tmp_path / "a.txt")) == ["ABC1", "ABC2"]
    assert probe.load_expected(str(tmp_path / "b.csv")) == ["ABC3", "ABC4"]


def test_missing_expected_gets_zero_row():
    stats, missing = probe.with_expected({"AA": row(50, 1)}, ["AA", "BB"], 60)
    assert missing == ["BB"]
    assert stats["BB"]["window_pct"] == 0.0 and stats["BB"]["longest_gap_s"] == 60


def test_ranking_prefers_min_window_then_gap():
    a = {"name": "a", "summary": probe.summarize({"x": row(40, 5), "y": row(90, 1)}, 6)}
    b = {"name": "b", "summary": probe.summarize({"x": row(60, 9), "y": row(70, 1)}, 6)}
    c = {"name": "c", "summary": probe.summarize({"x": row(60, 2), "y": row(70, 1)}, 6)}
    assert [r["name"] for r in probe.rank_matrix([a, b, c])] == ["c", "b", "a"]
