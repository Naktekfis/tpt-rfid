"""
Check an Electron EL-UHF-RMT01 and measure how well it reads the rack.
Stop the app first; only one program can hold the serial port.

  .venv/bin/python scripts/rmt01_probe.py [port] [--raw]
      [--power DBM] [--query Q,S,T] [--hop 8,9,10,11] [--demod MIX,IF,TH]
      [--select-reset] [--stats] [--confirm EPC] [--duration S] [--json FILE]

Without options it only reads: module info, region, channel, power, Query,
demodulator. --power/--query/--hop/--demod first switch the reader to volatile
settings (0x09 00; lost on power-off) and then apply them. --hop also sets
region 01 and turns hopping on; channels 0..11 = 920.125..922.875 MHz.
--select-reset sends a Select that puts every tag's S0 flag back to A before
each operation (0x0C + mode 0x12 00).
--target-toggle S flips the Query target A/B every S seconds during --stats.
--stats runs multi-poll inventory (0x27) for --duration seconds and prints,
per EPC: reads/s, share of 100 ms windows with a read, longest gap, RSSI.
--confirm EPC repeats the app's Select re-query (RFID_SELECT_CONFIRM_MODE) for
--duration seconds: Select that EPC (0x0C, S0 flag only, nothing written),
mode 0x12 00, single polls 0x22 for up to 2 s, then mode 0x12 01 again; prints
P(hit within 0.25/0.5/1/2 s) and how many other tags answered (leak).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

import serial

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils import rmt01  # noqa: E402

TIMEOUT = 1.0
WINDOW = 0.1  # s, the same window the reader driver will use as one round


def transact(ser, command: bytes, raw: bool) -> Optional[rmt01.Frame]:
    """Send one command and return its reply (or the error reply)."""
    ser.reset_input_buffer()
    if raw:
        print(f"  -> {command.hex(' ')}")
    ser.write(command)
    splitter = rmt01.FrameSplitter()
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        chunk = ser.read(ser.in_waiting or 1)
        for frame in splitter.feed(chunk):
            if raw:
                print(
                    f"  <- type {frame.type:02x} cmd {frame.cmd:02x} {frame.params.hex(' ')}"
                )
            if frame.type == rmt01.TYPE_RESPONSE and frame.cmd in (
                command[2],
                rmt01.CMD_ERROR,
            ):
                return frame
    print(f"  no reply to 0x{command[2]:02X}")
    return None


def checked(ser, command: bytes, raw: bool, what: str) -> Optional[rmt01.Frame]:
    frame = transact(ser, command, raw)
    if frame is not None and rmt01.error_code(frame) is not None:
        print(f"  {what}: error 0x{rmt01.error_code(frame):02X}")
        return None
    return frame


def read_settings(ser, raw: bool) -> Dict[str, object]:
    out: Dict[str, object] = {}
    for kind, name in ((0, "hardware"), (1, "software"), (2, "manufacturer")):
        f = checked(ser, rmt01.module_info_command(kind), raw, name)
        if f:
            out[name] = f.params[1:].decode("ascii", "replace")
    f = checked(ser, rmt01.read_command(rmt01.CMD_REGION_GET), raw, "region")
    if f:
        out["region"] = f.params[0]
    f = checked(ser, rmt01.read_command(rmt01.CMD_CHANNEL_GET), raw, "channel")
    if f:
        out["channel"] = f.params[0]
    f = checked(ser, rmt01.read_command(rmt01.CMD_POWER_GET), raw, "power")
    if f:
        out["power_dbm"] = rmt01.parse_power(f) / 100
    f = checked(ser, rmt01.read_command(rmt01.CMD_QUERY_GET), raw, "query")
    if f:
        out["query"] = rmt01.parse_query(f)
    f = checked(ser, rmt01.read_command(rmt01.CMD_DEMOD_GET), raw, "demod")
    if f:
        out["demod"] = rmt01.parse_demod(f)
    return out


def ints(text: str) -> List[int]:
    return [int(x, 0) for x in text.split(",")]


def apply_settings(ser, args) -> None:
    commands = [rmt01.volatile_settings_command()]
    if args.hop:
        commands += [
            rmt01.set_region_command(),
            rmt01.hop_list_command(ints(args.hop)),
            rmt01.auto_hop_command(True),
        ]
    if args.power is not None:
        commands.append(rmt01.set_power_command(round(args.power * 100)))
    if args.query:
        commands.append(rmt01.set_query_command(*ints(args.query)))
    if args.demod:
        commands.append(rmt01.set_demod_command(*ints(args.demod)))
    if args.select_reset:
        commands += [rmt01.select_all_command(), rmt01.select_mode_command(0)]
    else:  # undo an earlier run's --select-reset (volatile settings persist)
        commands.append(rmt01.select_mode_command(1))
    for command in commands:
        ok = checked(ser, command, args.raw, f"0x{command[2]:02X}")
        print(f"  set 0x{command[2]:02X}: {'ok' if ok else 'FAILED'}")


def run_stats(
    ser, duration: float, raw: bool, toggle: Optional[float] = None, query=None
) -> Dict[str, dict]:
    reads: Dict[str, List[float]] = {}
    rssi: Dict[str, List[int]] = {}
    splitter = rmt01.FrameSplitter()
    ser.reset_input_buffer()
    ser.write(rmt01.multi_inventory_command())
    start = last_frame = last_toggle = time.monotonic()
    target = 0
    end = start + duration
    while time.monotonic() < end:
        chunk = ser.read(ser.in_waiting or 1)
        now = time.monotonic()
        for frame in splitter.feed(chunk):
            last_frame = now
            if frame.type == rmt01.TYPE_NOTICE:
                tag = rmt01.parse_tag(frame)
                reads.setdefault(tag.epc, []).append(now - start)
                rssi.setdefault(tag.epc, []).append(tag.rssi)
            elif raw:
                print(
                    f"  <- type {frame.type:02x} cmd {frame.cmd:02x} {frame.params.hex(' ')}"
                )
        if toggle and now - last_toggle >= toggle:
            # Dual target: inventory A->B, then B->A, so read tags answer again.
            target ^= 1
            ser.write(rmt01.read_command(rmt01.CMD_STOP_MULTI))
            ser.write(rmt01.set_query_command(query[0], query[1], target))
            ser.write(rmt01.multi_inventory_command())
            last_toggle = last_frame = now
        # shortcut: re-arm after 1 s of silence; the docs do not say how a finished 0x27 ends
        if now - last_frame > 1.0:
            ser.write(rmt01.read_command(rmt01.CMD_STOP_MULTI))
            time.sleep(0.05)
            ser.write(rmt01.multi_inventory_command())
            last_frame = now
    ser.write(rmt01.read_command(rmt01.CMD_STOP_MULTI))
    windows = max(1, round(duration / WINDOW))
    result = {}
    for epc, times in sorted(reads.items()):
        edges = [0.0, *times, duration]
        result[epc] = {
            "reads_per_s": round(len(times) / duration, 1),
            "window_pct": round(
                100 * len({min(int(t / WINDOW), windows - 1) for t in times}) / windows,
                1,
            ),
            "longest_gap_s": round(max(b - a for a, b in zip(edges, edges[1:])), 2),
            "rssi_min": min(rssi[epc]),
            "rssi_median": statistics.median(rssi[epc]),
            "rssi_max": max(rssi[epc]),
        }
    return result


CONFIRM_STEPS = (0.25, 0.5, 1.0, 2.0)


def run_confirm(ser, epc: str, duration: float, raw: bool) -> Dict[str, object]:
    select = rmt01.select_epc_command(epc)  # validates the EPC first
    latencies: List[Optional[float]] = []
    leak = 0
    end = time.monotonic() + duration
    try:
        while time.monotonic() < end:
            if not checked(ser, select, raw, "select") or not checked(
                ser, rmt01.select_mode_command(0), raw, "select mode 0"
            ):
                break
            splitter = rmt01.FrameSplitter()
            start = time.monotonic()
            hit = None
            while hit is None and time.monotonic() - start < CONFIRM_STEPS[-1]:
                ser.write(rmt01.read_command(rmt01.CMD_INVENTORY))
                quiet = time.monotonic()
                done = False
                while not done and time.monotonic() - quiet < 0.08:
                    chunk = ser.read(ser.in_waiting or 1)
                    if chunk:
                        quiet = time.monotonic()
                    for frame in splitter.feed(chunk):
                        if frame.type == rmt01.TYPE_NOTICE:
                            tag = rmt01.parse_tag(frame)
                            if tag.epc == epc.upper():
                                hit = time.monotonic() - start
                            else:
                                leak += 1
                            done = True
                        elif rmt01.error_code(frame) is not None:
                            done = True
            latencies.append(hit)
            time.sleep(0.2)
    finally:
        checked(ser, rmt01.select_mode_command(1), raw, "select mode 1")
    n = len(latencies)
    return {
        "trials": n,
        "leak": leak,
        **{
            "p_hit_{}s".format(step): round(
                sum(1 for t in latencies if t is not None and t <= step) / n, 3
            )
            if n
            else None
            for step in CONFIRM_STEPS
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("port", nargs="?", default="/dev/ttyUSB0")
    parser.add_argument("--raw", action="store_true", help="print frames")
    parser.add_argument("--power", type=float, help="dBm, 15..26 (volatile)")
    parser.add_argument("--query", help="Q,SESSION,TARGET e.g. 4,0,0 (volatile)")
    parser.add_argument("--hop", help="channels 0..11 e.g. 8,9,10,11 (volatile)")
    parser.add_argument("--demod", help="MIXER,IF,THRESHOLD e.g. 3,6,0x1B0 (volatile)")
    parser.add_argument(
        "--select-reset", action="store_true", help="Select all tags to S0=A each round"
    )
    parser.add_argument(
        "--target-toggle", type=float, help="seconds between Query target A/B flips"
    )
    parser.add_argument("--stats", action="store_true", help="measure reads")
    parser.add_argument("--confirm", metavar="EPC", help="Select re-query trials")
    parser.add_argument("--duration", type=float, default=40.0)
    parser.add_argument("--json", help="write settings and stats to this file")
    args = parser.parse_args()

    if args.confirm:
        rmt01.select_epc_command(args.confirm)  # bad EPC: fail before the port
    with serial.Serial(args.port, rmt01.BAUDRATE, timeout=0.05) as ser:
        if (
            any(v is not None for v in (args.power, args.query, args.hop, args.demod))
            or args.select_reset
        ):
            apply_settings(ser, args)
        settings = read_settings(ser, args.raw)
        print(json.dumps(settings, indent=2))
        stats = (
            run_stats(
                ser,
                args.duration,
                args.raw,
                args.target_toggle,
                ints(args.query or "4,0,0"),
            )
            if args.stats
            else {}
        )
        confirm = (
            run_confirm(ser, args.confirm, args.duration, args.raw)
            if args.confirm
            else None
        )
    if confirm is not None:
        print(json.dumps({"confirm": confirm}, indent=2))
    for epc, s in stats.items():
        print(
            f"{epc}  {s['reads_per_s']:6.1f}/s  {s['window_pct']:5.1f}%  "
            f"gap {s['longest_gap_s']:5.2f}s  rssi {s['rssi_min']}/{s['rssi_median']}/{s['rssi_max']}"
        )
    if args.stats and not stats:
        print("no tags read")
    if args.json:
        Path(args.json).write_text(
            json.dumps(
                {"settings": settings, "stats": stats, "confirm": confirm}, indent=2
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
