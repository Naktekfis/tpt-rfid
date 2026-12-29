"""
Configuration management for the RFID Workshop Tool Monitoring System
"""

import os
import sys
from datetime import timedelta
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


def _station_env(name, default):
    """STATION_<name>, else the old KIOSK_<name> (kept for one release)."""
    return os.getenv("STATION_" + name) or os.getenv("KIOSK_" + name, default)


class Config:
    """Base configuration"""

    # get_config() refuses the default (and other public keys) in production.
    SECRET_KEY = os.getenv("SECRET_KEY") or "dev-secret-key-change-in-production"

    # Default: SQLite file under <repo>/instance. Set DATABASE_URL to override
    # (e.g. postgresql://... if psycopg2 is installed manually).
    _BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    _INSTANCE_DIR = os.path.join(_BASE_DIR, "instance")
    os.makedirs(_INSTANCE_DIR, exist_ok=True)
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", "sqlite:///" + os.path.join(_INSTANCE_DIR, "tpt_rfid.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = "uploads"
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}

    # werkzeug hash of the admin PIN; written by scripts/set_admin_pin.py.
    # Required in production; unset in development means DEFAULT_ADMIN_PIN.
    ADMIN_PIN_HASH = os.getenv("ADMIN_PIN_HASH")
    DEFAULT_ADMIN_PIN = "133133"

    # Session Security Settings
    SESSION_COOKIE_HTTPONLY = True  # Prevent JavaScript access to session cookie
    SESSION_COOKIE_SAMESITE = "Lax"  # CSRF protection
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)  # 8 hour session timeout for admin
    # CSRF token lives as long as the session: station pages stay open all day.
    WTF_CSRF_TIME_LIMIT = None

    # USB UHF reader (HW-VX6336). Disabled = mock reader (debug routes only).
    RFID_READER_ENABLED = os.getenv("RFID_READER_ENABLED", "false").lower() == "true"
    RFID_READER_MODEL = os.getenv("RFID_READER_MODEL", "vx6336")
    RFID_READER_PORT = os.getenv("RFID_READER_PORT", "/dev/ttyUSB0")
    RFID_READER_ADDR = int(os.getenv("RFID_READER_ADDR", "0"), 0)
    # Several readers of the same model on one rack, comma separated. Empty =
    # only RFID_READER_PORT. Beeps go to the reader at RFID_BEEP_READER (index).
    RFID_READER_PORTS = [
        p.strip() for p in os.getenv("RFID_READER_PORTS", "").split(",") if p.strip()
    ]
    RFID_BEEP_READER = int(os.getenv("RFID_BEEP_READER", "0"))
    # RFID_READER_MODEL=rmt01 (Electron EL-UHF-RMT01): volatile settings sent on
    # every connect. Hop channels 0..11 = 920.125..922.875 MHz; power in dBm;
    # QUERY = Q,SESSION,TARGET; reads below RSSI_MIN dBm are ignored (empty = keep all).
    # It has no buzzer: alarms beep on a VX6336, either one that also inventories
    # (RFID_VX6336_PORTS, it then takes the beeps) or one that only beeps (RFID_BEEPER_PORT).
    # 15 dBm read best of 15/20/26 with the VX6336 beside it (2026-12-20).
    RFID_RMT01_POWER = float(os.getenv("RFID_RMT01_POWER", "15"))
    # VX6336 readers that inventory beside the RMT01s (rmt01 model only), comma separated.
    RFID_VX6336_PORTS = [
        p.strip() for p in os.getenv("RFID_VX6336_PORTS", "").split(",") if p.strip()
    ]
    RFID_RMT01_HOP = [
        int(c) for c in os.getenv("RFID_RMT01_HOP", "8,9,10,11").split(",")
    ]
    RFID_RMT01_QUERY = [
        int(c) for c in os.getenv("RFID_RMT01_QUERY", "4,0,0").split(",")
    ]
    # DEMOD = MIXER,IF_GAIN,THRESHOLD (receiver gain; less = fewer saturated reads).
    RFID_RMT01_DEMOD = [
        int(c, 0) for c in os.getenv("RFID_RMT01_DEMOD", "1,4,0xB0").split(",")
    ]
    RFID_RMT01_RSSI_MIN = (
        int(os.environ["RFID_RMT01_RSSI_MIN"])
        if os.getenv("RFID_RMT01_RSSI_MIN")
        else None
    )
    RFID_BEEPER_PORT = os.getenv("RFID_BEEPER_PORT", "")
    # A configured reader port that does not exist (udev name lost after the
    # USB cables moved) falls back to any free CH340 reader bridge.
    RFID_PORT_FALLBACK = os.getenv("RFID_PORT_FALLBACK", "true").lower() == "true"
    # A tag must be away this long (s) before the same tag is reported again.
    RFID_ABSENT_TIMEOUT = float(os.getenv("RFID_ABSENT_TIMEOUT", "2.5"))
    # A tool tag not seen for this long (s) counts as gone from the reader field.
    RFID_MISSING_AFTER = float(os.getenv("RFID_MISSING_AFTER", "1.5"))
    # An unborrowed tool must stay gone this much longer (s) before the alarm,
    # so weak reads at the edge of the field do not raise false alarms.
    RFID_ALARM_CONFIRM_SECONDS = float(os.getenv("RFID_ALARM_CONFIRM_SECONDS", "0.5"))
    # Tags with long read gaps get a longer per-tag deadline (learned), but
    # the alarm never comes later than this (s) after the last read.
    RFID_ALARM_MAX_SECONDS = float(os.getenv("RFID_ALARM_MAX_SECONDS", "15"))
    # After a start or a reader stall, units unseen for this long (s) once every
    # reader runs become "missing" (no alarm); weak tags need more than one deadline.
    RFID_BOOT_GRACE_SECONDS = float(os.getenv("RFID_BOOT_GRACE_SECONDS", "15"))
    # A unit greyed by the rack gate (faded, no alarm) shows "missing" after this long (s).
    RFID_FADE_MAX_SECONDS = float(os.getenv("RFID_FADE_MAX_SECONDS", "1800"))
    # JSON file of the learned per-tag read gaps; unset = instance/, "" = off.
    RFID_PRESENCE_PROFILES = os.getenv("RFID_PRESENCE_PROFILES")
    # "v2" (default): the adaptive engine (utils/presence_v2.py) raises the
    # alarms and the legacy one (utils/presence.py) is only counted;
    # "shadow": the reverse; "legacy": the adaptive engine is off.
    RFID_PRESENCE_ENGINE = os.getenv("RFID_PRESENCE_ENGINE", "v2")
    # "strict" alternation, or "adaptive": the reader that best sees suspect
    # tags may keep the turn (2 in a row at most). Needs the shadow engine.
    RFID_SCHEDULER_MODE = os.getenv("RFID_SCHEDULER_MODE", "strict")
    # RSSI in the v2 engine (RMT01 reports it): "off", "shadow" (counted in
    # the presence diagnostics) or "enforce" (a tag read close to the reader
    # floor, or fading, waits for RFID_ALARM_MAX_SECONDS instead of leaving early).
    RFID_RSSI_MODE = os.getenv("RFID_RSSI_MODE", "off").lower()
    # RMT01 only: before "left", re-query that one tag with a Select (EPC mask)
    # for up to RFID_SELECT_CONFIRM_SECONDS. "off", "shadow" (left as before,
    # outcome counted) or "enforce" (a read cancels the departure).
    RFID_SELECT_CONFIRM_MODE = os.getenv("RFID_SELECT_CONFIRM_MODE", "off").lower()
    RFID_SELECT_CONFIRM_SECONDS = float(os.getenv("RFID_SELECT_CONFIRM_SECONDS", "1.0"))
    # Beep the reader when an unborrowed tool leaves.
    RFID_ALARM_ENABLED = os.getenv("RFID_ALARM_ENABLED", "true").lower() == "true"

    NFC_READER_ENABLED = os.getenv("NFC_READER_ENABLED", "false").lower() == "true"
    # "pn532" (I2C 0x24, the station reader), "pn532_uart" (PN532 on a USB-serial
    # adapter at NFC_READER_PORT) or "rc522" (SPI1, /dev/spidev0.0, RST pin 22).
    NFC_READER_MODEL = os.getenv("NFC_READER_MODEL", "pn532").lower()
    NFC_READER_PORT = os.getenv("NFC_READER_PORT", "/dev/ttyUSB0")
    # true: only KTM chips may register or open a session (utils/nfc_policy.py).
    # Off since the RC522 switch (2026-12-10): any card is read.
    # The exempt card and its one NIM are HMAC digests keyed by the pepper
    # (scripts/set_special_card.py writes all three into .env).
    NFC_CARD_POLICY = os.getenv("NFC_CARD_POLICY", "false").lower() == "true"
    NFC_POLICY_PEPPER = os.getenv("NFC_POLICY_PEPPER", "")
    NFC_SPECIAL_UID_HMAC = os.getenv("NFC_SPECIAL_UID_HMAC", "")
    NFC_SPECIAL_NIM_HMAC = os.getenv("NFC_SPECIAL_NIM_HMAC", "")

    # Camera remains available for tool photography.
    CAMERA_ENABLED = os.getenv("CAMERA_ENABLED", "false").lower() == "true"
    CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", "0"))
    # Private alarm evidence (photos, records and clips). When full, the oldest
    # clips are deleted; photos and records are never deleted automatically.
    SECURITY_STORAGE_DIR = os.getenv("SECURITY_STORAGE_DIR")
    SECURITY_MAX_STORAGE_BYTES = int(
        os.getenv("SECURITY_MAX_STORAGE_BYTES", str(2 * 1024**3))
    )
    CAMERA_OBSTRUCTION_SECONDS = float(os.getenv("CAMERA_OBSTRUCTION_SECONDS", "5"))
    CAMERA_RECOVERY_SECONDS = float(os.getenv("CAMERA_RECOVERY_SECONDS", "3"))
    # Camera rack-activity gate (utils/rack_activity.py) before a tool alarm:
    # "off", "shadow" (verdict logged to instance/rack_gate.jsonl, alarm as
    # before) or "enforce" (no hand at the rack: hold the alarm up to
    # RACK_GATE_HOLD_SECONDS after the last read, waiting for the tool back).
    RACK_GATE_MODE = os.getenv("RACK_GATE_MODE", "off").lower()
    RACK_GATE_HOLD_SECONDS = float(os.getenv("RACK_GATE_HOLD_SECONDS", "60"))
    RACK_GATE_ZONES = os.getenv("RACK_GATE_ZONES")  # unset: instance/rack_zones.json
    # Stable dark frames (frames arriving, no global jump, no foreground) count
    # as quiet instead of "unknown". Off: a covered lens also looks dark.
    RFID_RACK_GATE_DARK_QUIET = (
        os.getenv("RFID_RACK_GATE_DARK_QUIET", "false").lower() == "true"
    )
    # Keep a clip of every enforced hold (tuning).
    RACK_GATE_AUDIT_CLIPS = (
        os.getenv("RACK_GATE_AUDIT_CLIPS", "false").lower() == "true"
    )

    # Loan period in days (Transaction.due_at = borrow_time + LOAN_DAYS).
    LOAN_DAYS = 1  # user decision 2026-11-29; reminders at H and H+1
    # Automatic reminder emails (utils/loan_reminders.py): one when a borrow is
    # due, one LOAN_OVERDUE_REMINDER_DAYS later. Off until mail is configured.
    LOAN_REMINDERS_ENABLED = (
        os.getenv("LOAN_REMINDERS_ENABLED", "false").lower() == "true"
    )
    LOAN_OVERDUE_REMINDER_DAYS = int(os.getenv("LOAN_OVERDUE_REMINDER_DAYS", "1"))
    LOAN_REMINDER_INTERVAL_SECONDS = int(
        os.getenv("LOAN_REMINDER_INTERVAL_SECONDS", "300")
    )

    # Admin face login (utils/admin_face.py): only on the station screen, PIN
    # stays the fallback. Needs CAMERA_ENABLED and the models in FACE_MODEL_DIR.
    FACE_LOGIN_ENABLED = os.getenv("FACE_LOGIN_ENABLED", "false").lower() == "true"
    FACE_MODEL_DIR = os.getenv(
        "FACE_MODEL_DIR",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "face"),
    )
    # Passive liveness models and their real-face thresholds; a frame must pass
    # all of them (utils/liveness.py). Calibrate with scripts/face_spoof_bench.py.
    FACE_LIVENESS_MODELS = os.getenv("FACE_LIVENESS_MODELS", "mn3:0.3")
    # Remote enrolment (phone/PC camera; remote login is refused): mn3 rejected 7 of 13 real phone frames,
    # minifas_se 3 (2026-11-24), so remote frames use their own models.
    FACE_LIVENESS_MODELS_REMOTE = os.getenv(
        "FACE_LIVENESS_MODELS_REMOTE", "minifas_se:0.5"
    )
    # Face recognizer: arcface_mbf (default, more accurate) or sface. Faces
    # enrolled with one recognizer must be enrolled again after a switch.
    FACE_RECOGNIZER = os.getenv("FACE_RECOGNIZER", "arcface_mbf")
    # A face login on the shared station ends after this many minutes.
    FACE_SESSION_MINUTES = int(os.getenv("FACE_SESSION_MINUTES", "15"))
    # Empty = SFace default (cosine distance 0.637); lower is stricter.
    FACE_MATCH_THRESHOLD = (
        float(os.environ["FACE_MATCH_THRESHOLD"])
        if os.getenv("FACE_MATCH_THRESHOLD")
        else None
    )

    # Station session (NFC tap, then tools leaving/returning are
    # attributed to the student). Extended on every tool event, capped at
    # STATION_SESSION_MAX_SECONDS from now.
    STATION_SESSION_SECONDS = int(_station_env("SESSION_SECONDS", "60"))
    STATION_SESSION_EXTEND = int(_station_env("SESSION_EXTEND", "30"))
    STATION_SESSION_MAX_SECONDS = int(_station_env("SESSION_MAX_SECONDS", "120"))
    # An open alarm this young becomes a borrow by the student who identifies.
    ALARM_GRACE_SECONDS = int(os.getenv("ALARM_GRACE_SECONDS", "60"))
    # The station hides an alarm overlay after this long (or on "Tutup") so others
    # can use the station; the alarm itself stays open for admin.
    ALARM_OVERLAY_SECONDS = int(os.getenv("ALARM_OVERLAY_SECONDS", "30"))

    # Phone passkey login (routes/phone_routes.py): the WebAuthn relying party is
    # the public admin host behind the tunnel; station QR links point there too.
    WEBAUTHN_RP_ID = os.getenv("WEBAUTHN_RP_ID", "admin.labfabrikasi-itb.my.id")
    WEBAUTHN_ORIGIN = os.getenv(
        "WEBAUTHN_ORIGIN", "https://admin.labfabrikasi-itb.my.id"
    )
    PHONE_BASE_URL = os.getenv("PHONE_BASE_URL", WEBAUTHN_ORIGIN)

    GUIDEBOOK_URL = os.getenv("GUIDEBOOK_URL", "https://panduan-orbit-booth.rusticroot32.chatgpt.site").strip()

    # Photobooth (Lainnya ▸ Photobooth, utils/photobooth.py): strips stay in
    # PHOTOBOOTH_DIR (unset: instance/photobooth) for the visitor's QR download.
    PHOTOBOOTH_DIR = os.getenv("PHOTOBOOTH_DIR")
    # QR links point here; empty = PHONE_BASE_URL (the admin host, with a
    # Cloudflare Access Bypass for /pb). A separate host is locked to /pb/*.
    PHOTOBOOTH_BASE_URL = os.getenv("PHOTOBOOTH_BASE_URL", "")
    # Days a link lives; 0 = never (only the size cap removes old sets).
    PHOTOBOOTH_TTL_DAYS = float(os.getenv("PHOTOBOOTH_TTL_DAYS", "0"))
    PHOTOBOOTH_COUNTDOWN = int(os.getenv("PHOTOBOOTH_COUNTDOWN", "3"))
    # Each shot switches the camera to this size during its countdown (the
    # driver picks its nearest, usually the largest it has), then back to
    # 640x480. 0 = no switch.
    PHOTOBOOTH_STILL_WIDTH = int(os.getenv("PHOTOBOOTH_STILL_WIDTH", "3840"))
    PHOTOBOOTH_STILL_HEIGHT = int(os.getenv("PHOTOBOOTH_STILL_HEIGHT", "2160"))
    PHOTOBOOTH_MAX_STORAGE_BYTES = int(
        os.getenv("PHOTOBOOTH_MAX_STORAGE_BYTES", str(1024**3))
    )
    # Opening the booth lets the station browser keep shooting this long,
    # even after a 15-minute face-login session ends.
    PHOTOBOOTH_SESSION_HOURS = float(os.getenv("PHOTOBOOTH_SESSION_HOURS", "12"))


class DevelopmentConfig(Config):
    """Development configuration"""

    DEBUG = True
    FLASK_ENV = "development"
    # Allow non-HTTPS in development
    SESSION_COOKIE_SECURE = False


class ProductionConfig(Config):
    """Production configuration"""

    DEBUG = False
    FLASK_ENV = "production"
    # Require HTTPS in production
    SESSION_COOKIE_SECURE = True  # Only send cookie over HTTPS


# Configuration dictionary
config = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
}

# Keys anyone can read in this repo: a session cookie signed with one can be forged.
PUBLIC_SECRET_KEYS = {
    "",
    "dev-secret-key-change-in-production",
    "your-secret-key-here-generate-with-secrets.token_hex(32)",
    "synthetic-nfc-acceptance-key",
    "test",
    "demo",
}


def get_config():
    """Configuration for FLASK_ENV; exits rather than guess an unsafe one."""
    env = os.getenv("FLASK_ENV")
    if env not in config:
        sys.exit("ERROR: FLASK_ENV must be 'development' or 'production' (see .env.example).")
    if env == "production" and os.getenv("SECRET_KEY", "") in PUBLIC_SECRET_KEYS:
        sys.exit(
            "ERROR: SECRET_KEY must be a private random value in production. Generate one with: "
            "python -c 'import secrets; print(secrets.token_hex(32))'"
        )
    if env == "production" and not os.getenv("ADMIN_PIN_HASH"):
        sys.exit(
            "ERROR: ADMIN_PIN_HASH must be set in production. "
            "Set it with: python scripts/set_admin_pin.py"
        )
    return config[env]
