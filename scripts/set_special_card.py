"""
Choose the one exempt NFC card and the one NIM it may be registered to.

Stop the app first (it owns the NFC reader), run this, tap the card when asked, type
the NIM, then start the app again. Only HMAC digests go into .env
(NFC_POLICY_PEPPER, NFC_SPECIAL_UID_HMAC, NFC_SPECIAL_NIM_HMAC); the UID and NIM
are never printed or stored. Re-running replaces the previous choice and keeps
the existing pepper.

  .venv/bin/python scripts/set_special_card.py [path/to/.env]
"""

from __future__ import annotations

import getpass
import os
import secrets
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.set_admin_pin import set_env_value  # noqa: E402
from utils.nfc_policy import CardPolicy  # noqa: E402
from utils.nfc_reader import create_nfc_reader  # noqa: E402

TIMEOUT = 40.0


def read_uid() -> str:
    model = os.getenv("NFC_READER_MODEL", "rc522")
    reader = create_nfc_reader(enabled=True, model=model)
    tapped = threading.Event()
    reader.add_listener(lambda event: tapped.set())
    reader.start()
    try:
        if not tapped.wait(TIMEOUT):
            raise SystemExit("No card read in {:.0f} s.".format(TIMEOUT))
        return reader.latest_event()["uid"]
    finally:
        reader.stop()


def existing_pepper(text: str) -> str:
    for line in text.splitlines():
        if line.strip().startswith("NFC_POLICY_PEPPER="):
            return line.split("=", 1)[1].strip().strip("'\"")
    return ""


def main() -> int:
    env_path = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path(__file__).resolve().parents[1] / ".env"
    )
    nim = getpass.getpass("NIM allowed for this card: ").strip()
    if not nim.isdigit():
        print("NIM must be digits only.", file=sys.stderr)
        return 1
    print("Tap the card on the reader...", flush=True)
    uid = read_uid()

    text = env_path.read_text() if env_path.exists() else ""
    pepper = existing_pepper(text) or secrets.token_hex(32)
    policy = CardPolicy(pepper=pepper)
    for key, value in (
        ("NFC_POLICY_PEPPER", pepper),
        ("NFC_SPECIAL_UID_HMAC", policy.digest("uid", uid)),
        ("NFC_SPECIAL_NIM_HMAC", policy.digest("nim", nim)),
    ):
        text = set_env_value(text, key, value)
    env_path.write_text(text)
    os.chmod(env_path, 0o600)
    print("Saved the digests to {}. Start the app again.".format(env_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
