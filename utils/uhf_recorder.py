"""
UHF recording: every inventory round of every reader to one JSONL file per
session, for offline analysis. Pure logging, no classification.

Lines: one "header" (label, note, rack layout, EPC -> tool for the tools in
the rack, reader info, app version and RFID_* config), a "round" per reader
round (also rejected ones), a "reader" when a reader's 0x21 info changes
(reconnect or resync), "event" for manual markers and layout changes,
"activity" for the camera rack-gate samples (when the gate runs) and a
"footer" on stop. A file without footer was interrupted (restart, crash).

Only EPCs of registered (not deleted) tools are written; any other EPC is
only counted, so stray cards and tags leave no identifier in the file.

The rack layout (width, row gap, per tool: in rack, row, x) is kept in
layout.json next to the sessions and outlives them.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from collections import deque
from datetime import datetime
from typing import Callable, Dict, List, Optional

from .helpers import utc_to_wib
from .rfid_frequency import capabilities
from .vx6336 import ReaderInfo

logger = logging.getLogger(__name__)

READER_LABELS = ("A · bawah", "B · atas")
ROWS = 4
TAIL_LINES = 6
# Flush at most this often (s) and on stop: a flush per round in the reader
# thread perturbed the round rate being measured. A crash loses <= this much.
FLUSH_INTERVAL = 0.25
MAX_TEXT = 200
# A forgotten recording (~0.8 GB/day) must not fill the SD card.
MAX_SESSION_BYTES = 200 * 1024 * 1024
MAX_SESSION_SECONDS = 4 * 3600
MIN_FREE_BYTES = 1024 ** 3
SESSION_RE = re.compile(r"^sesi-\d{4}-\d{2}-\d{2}-\d{4}(-\d+)?\.jsonl$")


def reader_letter(index: int) -> str:
    return chr(ord("A") + index)


def reader_label(index: int) -> str:
    if index < len(READER_LABELS):
        return READER_LABELS[index]
    return reader_letter(index)


def _utc(dt: datetime) -> str:
    return dt.isoformat(timespec="milliseconds") + "Z"


def app_version(repo_dir: str) -> Optional[str]:
    """APP_VERSION (set in the Docker image), else `git describe`, else None."""
    baked = os.environ.get("APP_VERSION")
    if baked and baked != "dev":
        return baked
    try:
        out = subprocess.run(
            ["git", "describe", "--tags", "--always", "--dirty"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def _number(value, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("not a number")
    if not low <= value <= high:
        raise ValueError("out of range")
    return float(value)


class RackLayout:
    """Rack geometry and tool placement, persisted as JSON."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self._data = {"rack_width_cm": 60.0, "row_gap_cm": 10.0, "tools": {}}
        try:
            with open(path, encoding="utf-8") as f:
                stored = json.load(f)
            self.update(stored, save=False)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError):
            logger.warning("Rack layout %s unreadable; using defaults", path)

    def snapshot(self) -> dict:
        with self._lock:
            return json.loads(json.dumps(self._data))

    def tool(self, tool_id) -> dict:
        with self._lock:
            entry = self._data["tools"].get(str(tool_id), {})
        return {
            "in_rack": entry.get("in_rack", False),
            "row": entry.get("row", 1),
            "x": entry.get("x", 0.5),
        }

    def update(self, changes: dict, valid_ids=None, save: bool = True) -> dict:
        """Apply validated changes; return what was applied. ValueError if bad."""
        if not isinstance(changes, dict):
            raise ValueError("layout must be an object")
        applied: Dict = {}
        if "rack_width_cm" in changes:
            applied["rack_width_cm"] = _number(changes["rack_width_cm"], 1, 1000)
        if "row_gap_cm" in changes:
            applied["row_gap_cm"] = _number(changes["row_gap_cm"], 0, 1000)
        tools = changes.get("tools") or {}
        if not isinstance(tools, dict):
            raise ValueError("tools must be an object")
        applied_tools: Dict[str, dict] = {}
        for key, entry in tools.items():
            key = str(key)
            if not key.isdigit() or (valid_ids is not None and key not in valid_ids):
                raise ValueError("unknown tool")
            if not isinstance(entry, dict):
                raise ValueError("tool entry must be an object")
            out = {}
            if "in_rack" in entry:
                if not isinstance(entry["in_rack"], bool):
                    raise ValueError("in_rack must be true/false")
                out["in_rack"] = entry["in_rack"]
            if "row" in entry:
                row = entry["row"]
                if isinstance(row, bool) or row not in range(1, ROWS + 1):
                    raise ValueError("row out of range")
                out["row"] = row
            if "x" in entry:
                out["x"] = round(_number(entry["x"], 0, 1), 2)
            if out:
                applied_tools[key] = out
        if applied_tools:
            applied["tools"] = applied_tools
        with self._lock:
            for k in ("rack_width_cm", "row_gap_cm"):
                if k in applied:
                    self._data[k] = applied[k]
            for key, out in applied_tools.items():
                self._data["tools"].setdefault(key, {}).update(out)
            data = json.dumps(self._data, indent=1)
        if save and applied:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(data)
            os.replace(tmp, self.path)
        return applied


class UHFRecorder:
    def __init__(
        self,
        directory: str,
        readers: List,
        tools: Callable[[], List[dict]],
        meta: Callable[[], dict] = dict,
        clock: Callable[[], float] = time.monotonic,
        utcnow: Callable[[], datetime] = datetime.utcnow,
    ):
        """`readers`: the physical readers (index = A, B, ...); `tools()`:
        active units as {"tool_id", "name", "epc"} (called on start, in a
        request); `meta()`: app version and config for the header."""
        self.directory = directory
        self.readers = list(readers)
        self._tools = tools
        self._meta = meta
        self._clock = clock
        self._utcnow = utcnow
        self.layout = RackLayout(os.path.join(directory, "layout.json"))
        self._lock = threading.Lock()
        self._file = None
        self._name: Optional[str] = None
        self.last_error: Optional[str] = None
        for index, reader in enumerate(self.readers):
            reader.add_raw_round_listener(self._listener(index))

    # ---- session ----

    @property
    def recording(self) -> bool:
        return self._file is not None

    def start(self, label: str = "", note: str = "") -> str:
        """Open a new session file and write its header; return the file name."""
        tools = self._tools()
        meta = self._meta()
        with self._lock:
            if self._file is not None:
                raise RuntimeError("already recording")
            os.makedirs(self.directory, exist_ok=True)
            if shutil.disk_usage(self.directory).free < MIN_FREE_BYTES:
                raise OSError("Ruang disk kurang dari 1 GB, rekaman tidak dimulai")
            started = self._utcnow()
            base = "sesi-" + utc_to_wib(started).strftime("%Y-%m-%d-%H%M")
            name, n = base + ".jsonl", 1
            while True:
                try:
                    f = open(os.path.join(self.directory, name), "x", encoding="utf-8")
                    break
                except FileExistsError:
                    n += 1
                    name = "{}-{}.jsonl".format(base, n)
            self._file, self._name = f, name
            self._flushed_at = self._clock()
            self.last_error = None
            self._lines = 0
            self._size = 0
            self._tail: deque = deque(maxlen=TAIL_LINES)
            self._t0 = self._clock()
            self._started = started
            self._label, self._note = label, note
            self._markers: List[dict] = []
            self._epc_tool = {t["epc"]: t for t in tools}
            self._counts = [
                {"total": 0, "status": {}, "no_response": 0, "reader_changes": 0}
                for _ in self.readers
            ]
            self._unregistered = 0
            self._seen: Dict[str, List[int]] = {}
            self._last_seen: Dict[str, float] = {}
            self._last_info = [getattr(r, "reader_info", None) for r in self.readers]
            self._write(
                {
                    "type": "header",
                    "format": 1,
                    "utc": _utc(started),
                    "t": round(self._t0, 4),
                    "file": name,
                    "label": label,
                    "note": note,
                    "rack": self._rack(tools),
                    "readers": [self._reader_meta(i) for i in range(len(self.readers))],
                    # From the readers, not assumed. Files written before
                    # recorder_version 2 say "simultaneous" whatever ran.
                    "scan_mode": self._scan_mode(),
                    # 3: round lines may carry "rssi"; "confirm" lines
                    "recorder_version": 3,
                    "inventory_command": "0x01",
                    **meta,
                }
            )
        logger.info("UHF recording started: %s", name)
        return name

    def stop(self, reason: str = "stop") -> bool:
        with self._lock:
            return self._stop_locked(reason)

    def _stop_locked(self, reason: str) -> bool:
        if self._file is None:
            return False
        name = self._name
        self._write(
            {
                "type": "footer",
                "utc": _utc(self._utcnow()),
                "t": round(self._clock(), 4),
                "lines": self._lines + 1,
                "reason": reason,
            }
        )
        self._close()
        logger.info("UHF recording stopped: %s (%s)", name, reason)
        return True

    def _scan_mode(self) -> str:
        modes = {getattr(r, "scan_mode", "unknown") for r in self.readers}
        return modes.pop() if len(modes) == 1 else "mixed"

    def _close(self) -> None:
        try:
            self._file.close()
        except OSError:
            logger.exception("UHF recording close failed")
        self._file = None
        self._t_end = self._clock()  # freezes the shown elapsed time after Stop

    def _write(self, obj: dict) -> None:
        """Append one line (lock held); a write error ends the session."""
        if self._file is None:
            return
        line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        try:
            self._file.write(line + "\n")
            now = self._clock()
            if now - self._flushed_at >= FLUSH_INTERVAL or obj["type"] not in (
                "round",
                "activity",
            ):
                self._file.flush()
                self._flushed_at = now
        except OSError as exc:
            logger.exception("UHF recording write failed; recording stopped")
            self.last_error = str(exc)
            self._close()
            return
        self._lines += 1
        self._size += len(line.encode("utf-8")) + 1
        self._tail.append(line)
        if obj["type"] != "footer" and (
            self._size > MAX_SESSION_BYTES
            or now - self._t0 > MAX_SESSION_SECONDS
        ):
            self._stop_locked("size")

    def _rack(self, tools: List[dict]) -> dict:
        layout = self.layout.snapshot()
        gap = layout["row_gap_cm"]
        placed = []
        for t in tools:
            spot = self.layout.tool(t["tool_id"])
            if not spot["in_rack"]:
                continue
            row = spot["row"]
            placed.append(
                {
                    "tool_id": t["tool_id"],
                    "name": t["name"],
                    "epc": t["epc"],
                    "row": row,
                    "x": spot["x"],
                    "x_cm": round(spot["x"] * layout["rack_width_cm"], 1),
                    # Reader B is above row 1, reader A below the last row.
                    "dist_cm": {"A": (ROWS + 1 - row) * gap, "B": row * gap},
                }
            )
        return {
            "width_cm": layout["rack_width_cm"],
            "row_gap_cm": gap,
            "rows": ROWS,
            "geometry": "row 1 top; reader B above row 1, reader A below row 4; "
            "x 0 = left seen from the front",
            "tools": placed,
        }

    def _reader_meta(self, index: int) -> dict:
        reader = self.readers[index]
        status = reader.status()
        info = getattr(reader, "reader_info", None)
        return {
            "reader": index,
            "name": reader_letter(index),
            "label": reader_label(index),
            "mode": status.get("mode"),
            "port": status.get("port"),
            "active_port": status.get("active_port"),
            "info": info._asdict() if info is not None else None,
            "frequency": capabilities(info) if isinstance(info, ReaderInfo) else None,
            "scan_mode": getattr(reader, "scan_mode", "unknown"),
        }

    # ---- reader threads ----

    def _listener(self, index: int) -> Callable[[dict], None]:
        def on_raw_round(info: dict) -> None:
            self._on_round(index, info)

        return on_raw_round

    def _on_round(self, index: int, raw: dict) -> None:
        with self._lock:
            if self._file is None:
                return
            counts = self._counts[index]
            info = getattr(self.readers[index], "reader_info", None)
            if info is not self._last_info[index]:
                self._last_info[index] = info
                if info is not None:
                    counts["reader_changes"] += 1
                    self._write(
                        {
                            "type": "reader",
                            "utc": _utc(self._utcnow()),
                            "t": round(self._clock(), 4),
                            "reason": "reader_info",
                            **self._reader_meta(index),
                        }
                    )
            if raw.get("kind") == "confirm":  # RMT01 targeted Select re-query
                self._write(self._confirm_line(index, raw))
                return
            statuses = list(raw.get("statuses") or [])
            epcs = list(raw.get("epcs") or [])
            known = [e for e in epcs if e in self._epc_tool]
            unregistered = len(epcs) - len(known)
            t1 = raw.get("t1", raw.get("t0"))
            line = {
                "type": "round",
                "t0": round(raw.get("t0") or 0.0, 4),
                "t1": round(t1 or 0.0, 4),
                "utc": _utc(self._utcnow()),
                "reader": index,
                "name": reader_letter(index),
                "statuses": ["0x{:02X}".format(s) for s in statuses],
                "no_response": bool(raw.get("no_response")),
                "complete": bool(raw.get("complete")),
                "valid": bool(raw.get("valid")),
                # Only rounds with accepted=true reached presence; older
                # files lack the field (judge them by complete/valid).
                "accepted": bool(raw.get("accepted_for_presence")),
                "epcs": known,
            }
            if unregistered:
                line["unregistered"] = unregistered
            rssi = raw.get("rssi")
            if rssi:
                line["rssi"] = {e: rssi[e] for e in known if e in rssi}
            self._write(line)
            counts["total"] += 1
            if line["no_response"]:
                counts["no_response"] += 1
            else:
                key = line["statuses"][-1] if statuses else "error"
                counts["status"][key] = counts["status"].get(key, 0) + 1
            self._unregistered += unregistered
            for epc in set(known):
                seen = self._seen.setdefault(epc, [0] * len(self.readers))
                seen[index] += 1
                self._last_seen[epc] = t1 or self._clock()

    def _confirm_line(self, index: int, raw: dict) -> dict:
        line = {
            "type": "confirm",
            "t0": round(raw.get("t0") or 0.0, 4),
            "t1": round(raw.get("t1") or 0.0, 4),
            "utc": _utc(self._utcnow()),
            "reader": index,
            "name": reader_letter(index),
            "seen": bool(raw.get("seen")),
            "rssi": raw.get("rssi"),
            "polls": raw.get("polls"),
            "leak": raw.get("leak"),
        }
        if raw.get("epc") in self._epc_tool:
            line["epc"] = raw["epc"]
        else:
            line["unregistered"] = True
        return line

    def on_activity(self, sample: dict) -> None:
        """RackActivity listener: the camera gate's samples, for replay."""
        with self._lock:
            if self._file is not None:
                self._write({"type": "activity", **sample})

    # ---- markers and layout ----

    def event(self, kind: str, **fields) -> bool:
        """Write an event line; False if not recording."""
        with self._lock:
            if self._file is None:
                return False
            now = self._clock()
            self._write(
                {
                    "type": "event",
                    "t": round(now, 4),
                    "utc": _utc(self._utcnow()),
                    "kind": kind,
                    **fields,
                }
            )
            if kind == "marker":
                self._markers.append(
                    {"elapsed_s": now - self._t0, "text": fields["text"]}
                )
            elif kind == "label":
                self._label = fields.get("label", self._label)
                self._note = fields.get("note", self._note)
            return True

    def update_layout(self, changes: dict, valid_ids=None) -> dict:
        applied = self.layout.update(changes, valid_ids)
        if applied:
            self.event("layout", change=applied)
        return applied

    # ---- state for the page ----

    def state(self) -> dict:
        now = self._clock()
        with self._lock:
            out = {
                "recording": self._file is not None,
                "error": self.last_error,
                "readers": [self._reader_meta(i) for i in range(len(self.readers))],
            }
            if self._name is None:
                return out
            end = now if self._file is not None else self._t_end
            # The last session's numbers stay visible after Stop.
            out.update(
                {
                    "file": self._name,
                    "label": self._label,
                    "note": self._note,
                    "elapsed_s": round(end - self._t0, 1),
                    "lines": self._lines,
                    "size": self._size,
                    "counts": [dict(c, status=dict(c["status"])) for c in self._counts],
                    "unregistered": self._unregistered,
                    "seen": {
                        str(self._epc_tool[epc]["tool_id"]): {
                            "readers": list(counts),
                            "age_s": round(end - self._last_seen[epc], 1),
                        }
                        for epc, counts in self._seen.items()
                    },
                    "tail": list(self._tail),
                    "markers": list(self._markers),
                }
            )
            return out

    # ---- stored sessions ----

    def path(self, name: str) -> Optional[str]:
        if not SESSION_RE.match(name or ""):
            return None
        path = os.path.join(self.directory, name)
        return path if os.path.isfile(path) else None

    def sessions(self) -> List[dict]:
        try:
            names = sorted(
                (n for n in os.listdir(self.directory) if SESSION_RE.match(n)),
                reverse=True,
            )
        except FileNotFoundError:
            return []
        current = self._name if self._file is not None else None
        return [self._session_info(n, n == current) for n in names]

    def _session_info(self, name: str, current: bool) -> dict:
        path = os.path.join(self.directory, name)
        size = os.path.getsize(path)
        header, last, lines = {}, {}, 0
        with open(path, "rb") as f:
            first = f.readline()
            f.seek(max(0, size - 65536))
            tail = f.read().splitlines()
            f.seek(0)
            for chunk in iter(lambda: f.read(1 << 20), b""):
                lines += chunk.count(b"\n")
        try:
            header = json.loads(first)
        except ValueError:
            pass
        for raw in reversed(tail):
            try:
                last = json.loads(raw)
                break
            except ValueError:
                continue  # a line cut by a crash
        footer = last if last.get("type") == "footer" else None
        end_t = last.get("t1", last.get("t"))
        start_t = header.get("t")
        duration = (
            end_t - start_t
            if isinstance(end_t, (int, float)) and isinstance(start_t, (int, float))
            else None
        )
        return {
            "file": name,
            "label": header.get("label", ""),
            "started_utc": header.get("utc"),
            "duration_s": round(duration, 1) if duration is not None else None,
            "lines": lines,
            "size": size,
            "stop_reason": "recording"
            if current
            else (footer["reason"] if footer else "interrupted"),
        }
