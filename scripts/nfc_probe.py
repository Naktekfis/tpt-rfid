#!/usr/bin/env python3
"""Read-only NFC reader probe (RC522 or PN532). Never prints or persists the card UID;
prints the chip profile (ATQA, SAK, ATS) the KTM check compares."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.nfc_reader import NFC_READERS, create_nfc_reader  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=30.0)
    parser.add_argument("--model", choices=sorted(NFC_READERS), default="rc522")
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error("duration must be positive")
    reader = create_nfc_reader(enabled=True, model=args.model)
    count = 0

    def detected(event):
        nonlocal count
        count += 1
        print(
            "CARD: count={} UID_length={} chip={}".format(
                count, len(event["uid"]) // 2, event.get("card")
            ),
            flush=True,
        )

    reader.add_listener(detected)
    reader.start()
    previous = None
    connected_once = False
    try:
        deadline = time.monotonic() + args.duration
        while time.monotonic() < deadline:
            status = reader.status()
            state = (status["connected"], status["firmware"])
            connected_once |= status["connected"]
            if state != previous:
                print("STATUS: connected={} firmware={}".format(*state), flush=True)
                previous = state
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        reader.stop()
    print("STOPPED: detections={}".format(count), flush=True)
    return 0 if connected_once else 1


if __name__ == "__main__":
    raise SystemExit(main())
