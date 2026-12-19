"""
RFID Workshop Tool Monitoring System - Main Flask Application
A touchscreen station application for workshop tool borrowing using RFID cards
"""

import time
import os
import logging
import functools
import csv
import io
import atexit
import platform
from datetime import datetime
import openpyxl
from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    redirect,
    url_for,
    Response,
    session,
    send_file,
)
from flask_mail import Mail, Message
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash

from config import get_config
from utils import (
    DatabaseHandler,
    db,
    sanitize_input,
    validate_record_id,
    create_rfid_reader,
)
from utils.camera import create_camera
from utils.borrowers import parse_non_student
from utils.helpers import is_station_request
from utils.station import Station
from utils.nfc_policy import CardPolicy
from utils.nfc_reader import create_nfc_reader
from utils.nfc_service import NFCService, NFCCaptureError
from routes.nfc_routes import capture_owner, create_nfc_blueprint
from utils.presence import PresenceMonitor
from utils.presence_v2 import AdaptivePresence
from utils.tool_presence import ToolPresenceService
from utils.experiment_mode import ExperimentMode
from utils.rack_activity import NullActivity, RackActivity, RackGate
from utils.security import SecurityService
from utils.loan_reminders import LoanReminderService, log_email
from utils import roster

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
app.config.from_object(get_config())


@app.url_defaults
def static_cache_buster(endpoint, values):
    """?v=<mtime> on static URLs: a deploy reaches the station without a hard refresh."""
    if endpoint == "static" and "filename" in values and "v" not in values:
        try:
            values["v"] = int(
                os.path.getmtime(os.path.join(app.static_folder, values["filename"]))
            )
        except OSError:
            pass


# Configure Flask-Mail
app.config["MAIL_SERVER"] = os.getenv("MAIL_SERVER", "smtp.gmail.com")
app.config["MAIL_PORT"] = int(os.getenv("MAIL_PORT", 587))
app.config["MAIL_USE_TLS"] = os.getenv("MAIL_USE_TLS", "True").lower() == "true"
app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME")
app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD")
app.config["MAIL_DEFAULT_SENDER"] = os.getenv(
    "MAIL_DEFAULT_SENDER", os.getenv("MAIL_USERNAME")
)

# Initialize Flask-Mail
mail = Mail(app)
logger.info(f"Flask-Mail configured with server: {app.config['MAIL_SERVER']}")

# Initialize CSRF Protection
csrf = CSRFProtect(app)
logger.info("CSRF Protection enabled")

# Rate limiter: no global default. A station is a single IP that polls
# /api/check_rfid every second (and /cv/* faster), so a per-IP default
# limit would lock the UI within a minute. Only the routes with an
# explicit @limiter.limit (login, register, borrow/return, email) are limited.
limiter = Limiter(
    get_remote_address,
    app=app,
    storage_uri="memory://",
)

# Initialize database handler with PostgreSQL
database = DatabaseHandler(app)
migrate = Migrate(app, db)
logger.info("PostgreSQL database handler initialized successfully")

CV_BENCHMARK_AVAILABLE = False

# UHF handles tool presence only.
rfid_reader = create_rfid_reader(
    enabled=app.config.get("RFID_READER_ENABLED", False),
    model=app.config.get("RFID_READER_MODEL", "vx6336"),
    port=app.config.get("RFID_READER_PORT", "/dev/ttyUSB0"),
    ports=app.config.get("RFID_READER_PORTS") or None,
    primary=app.config.get("RFID_BEEP_READER", 0),
    addr=app.config.get("RFID_READER_ADDR", 0),
    absent_timeout=app.config.get("RFID_ABSENT_TIMEOUT", 2.5),
    port_fallback=app.config.get("RFID_PORT_FALLBACK", True),
    beeper_port=app.config.get("RFID_BEEPER_PORT") or None,
    vx6336_ports=app.config.get("RFID_VX6336_PORTS") or None,
    rmt01=dict(
        power_cdbm=round(app.config.get("RFID_RMT01_POWER", 26) * 100),
        hop=app.config.get("RFID_RMT01_HOP", [8, 9, 10, 11]),
        query=app.config.get("RFID_RMT01_QUERY", [4, 0, 0]),
        rssi_min=app.config.get("RFID_RMT01_RSSI_MIN"),
        demod=app.config.get("RFID_RMT01_DEMOD", [1, 4, 0xB0]),
    ),
)
# Admin experiment mode (Perekaman UHF): pauses presence handling and station.
experiment_mode = ExperimentMode()
# Tool presence: "is the tagged tool in the reader field" per inventory round.
_missing_after = app.config.get("RFID_MISSING_AFTER", 1.5)
_max_missing_after = app.config.get("RFID_ALARM_MAX_SECONDS", 15.0) - app.config.get(
    "RFID_ALARM_CONFIRM_SECONDS", 0.5
)
_engine = app.config.get("RFID_PRESENCE_ENGINE", "v2")
_scheduler = app.config.get("RFID_SCHEDULER_MODE", "strict")
if _engine not in ("legacy", "shadow", "v2") or _scheduler not in (
    "strict",
    "adaptive",
):
    raise ValueError(
        "RFID_PRESENCE_ENGINE: legacy|shadow|v2; RFID_SCHEDULER_MODE: strict|adaptive"
    )
_rssi_mode = app.config.get("RFID_RSSI_MODE", "off")
_confirm_mode = app.config.get("RFID_SELECT_CONFIRM_MODE", "off")
_confirm_seconds = app.config.get("RFID_SELECT_CONFIRM_SECONDS", 1.0)
if _rssi_mode not in ("off", "shadow", "enforce") or _confirm_mode not in (
    "off",
    "shadow",
    "enforce",
):
    raise ValueError("RFID_RSSI_MODE / RFID_SELECT_CONFIRM_MODE: off|shadow|enforce")
if _confirm_mode != "off" and not hasattr(rfid_reader, "set_confirm"):
    logger.warning(
        "RFID_SELECT_CONFIRM_MODE=%s needs one RMT01 reader; turned off", _confirm_mode
    )
    _confirm_mode = "off"
presence_service = ToolPresenceService(
    app,
    database,
    rfid_reader,
    PresenceMonitor(missing_after=_missing_after, max_missing_after=_max_missing_after),
    alarm_enabled=app.config.get("RFID_ALARM_ENABLED", True),
    alarm_confirm_seconds=app.config.get("RFID_ALARM_CONFIRM_SECONDS", 0.5),
    background=True,
    experiment=experiment_mode,
    profile_path=app.config.get("RFID_PRESENCE_PROFILES")
    if app.config.get("RFID_PRESENCE_PROFILES") is not None
    else os.path.join(app.instance_path, "presence_profiles.json"),
    shadow=AdaptivePresence(
        _missing_after,
        _max_missing_after,
        rssi_mode=_rssi_mode,
        confirm_mode=_confirm_mode,
        confirm_seconds=_confirm_seconds,
    )
    if _engine in ("shadow", "v2")
    else None,
    shadow_acts=_engine == "v2",
    boot_grace=app.config.get("RFID_BOOT_GRACE_SECONDS", 15.0),
    fade_max=app.config.get("RFID_FADE_MAX_SECONDS", 1800.0),
)
if (
    _scheduler == "adaptive"
    and presence_service.shadow
    and hasattr(rfid_reader, "set_priority")
):
    _shadow = presence_service.shadow
    rfid_reader.set_priority(lambda: _shadow.hint)
if _confirm_mode != "off" and presence_service.shadow:
    presence_service.shadow.confirmer = True
    rfid_reader.set_confirm(
        presence_service.shadow.next_confirm,
        presence_service.shadow.confirm_result,
        _confirm_seconds,
    )
# Camera for tool photographs.
camera = create_camera(
    enabled=app.config.get("CAMERA_ENABLED", False),
    index=app.config.get("CAMERA_INDEX", 0),
)
station = Station(
    app,
    database,
    session_seconds=app.config.get("STATION_SESSION_SECONDS", 60),
    extend_seconds=app.config.get("STATION_SESSION_EXTEND", 30),
    max_seconds=app.config.get("STATION_SESSION_MAX_SECONDS", 120),
    alarm_grace_seconds=app.config.get("ALARM_GRACE_SECONDS", 60),
    experiment=experiment_mode,
)
presence_service.station = station
security_service = SecurityService(
    camera,
    rfid_reader,
    storage_dir=app.config.get("SECURITY_STORAGE_DIR")
    or os.path.join(app.instance_path, "security"),
    enabled=app.config.get("CAMERA_ENABLED", False),
    alarm_enabled=app.config.get("RFID_ALARM_ENABLED", True),
    debounce_seconds=app.config.get("CAMERA_OBSTRUCTION_SECONDS", 5.0),
    recovery_seconds=app.config.get("CAMERA_RECOVERY_SECONDS", 3.0),
    max_storage_bytes=app.config.get("SECURITY_MAX_STORAGE_BYTES", 2 * 1024**3),
)
security_service.experiment = experiment_mode
presence_service.alarm_observer = security_service.record_tool_alarm
_gate_mode = app.config.get("RACK_GATE_MODE", "off")
rack_activity = (
    RackActivity(
        camera,
        app.config.get("RACK_GATE_ZONES")
        or os.path.join(app.instance_path, "rack_zones.json"),
        condition=lambda: security_service.condition,
        dark_quiet=app.config.get("RFID_RACK_GATE_DARK_QUIET", False),
    )
    if _gate_mode != "off" and not camera.status().get("mock")
    else NullActivity()
)
security_service.activity = rack_activity
presence_service.gate = RackGate(
    rack_activity,
    _gate_mode,
    hold_seconds=app.config.get("RACK_GATE_HOLD_SECONDS", 60.0),
    log_path=os.path.join(app.instance_path, "rack_gate.jsonl"),
    on_hold=security_service.record_gate_hold
    if app.config.get("RACK_GATE_AUDIT_CLIPS")
    else None,
    unknown_seconds=app.config.get("RFID_ALARM_MAX_SECONDS", 15.0),
)
# `python app.py` with debug runs a reloader parent that only watches files
# and a child (WERKZEUG_RUN_MAIN) that serves; only the child may own the
# serial port. gunicorn imports this module as "app" and always starts it.
_reloader_parent = (
    __name__ == "__main__"
    and app.debug
    and os.environ.get("WERKZEUG_RUN_MAIN") != "true"
)
nfc_reader = create_nfc_reader(
    enabled=app.config.get("NFC_READER_ENABLED", False),
    model=app.config.get("NFC_READER_MODEL", "pn532"),
)
card_policy = CardPolicy(
    pepper=app.config.get("NFC_POLICY_PEPPER", ""),
    special_uid_hmac=app.config.get("NFC_SPECIAL_UID_HMAC", ""),
    special_nim_hmac=app.config.get("NFC_SPECIAL_NIM_HMAC", ""),
    enforce=app.config.get("NFC_CARD_POLICY", True),
)
nfc_service = NFCService(app, nfc_reader, station, policy=card_policy)


def send_reminder_mail(recipient: str, subject: str, body: str) -> None:
    mail.send(
        Message(
            subject=subject,
            sender=("Lab Fabrikasi Teknik Fisika ITB", app.config["MAIL_USERNAME"]),
            recipients=[recipient],
            body=body,
        )
    )


loan_reminders = LoanReminderService(
    app,
    send_reminder_mail,
    interval=app.config.get("LOAN_REMINDER_INTERVAL_SECONDS", 300),
    overdue_days=app.config.get("LOAN_OVERDUE_REMINDER_DAYS", 2),
)
if not _reloader_parent:
    rfid_reader.start()
    camera.start()
    nfc_reader.start()
    security_service.start()
    if app.config.get("LOAN_REMINDERS_ENABLED"):
        if app.config["MAIL_USERNAME"] and app.config["MAIL_PASSWORD"]:
            loan_reminders.start()
            logger.info("Loan reminder emails on")
        else:
            logger.warning("LOAN_REMINDERS_ENABLED but MAIL_USERNAME/PASSWORD unset")

# Ensure upload folder exists
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

# Admin PIN: werkzeug hash from .env (set it with scripts/set_admin_pin.py),
# else the default PIN from config.
ADMIN_PIN_HASH = app.config.get("ADMIN_PIN_HASH")
if not ADMIN_PIN_HASH:
    ADMIN_PIN_HASH = generate_password_hash(app.config["DEFAULT_ADMIN_PIN"])
    logger.info("ADMIN_PIN_HASH not set: using the default admin PIN")


def admin_required(f):
    """
    Decorator that protects admin API endpoints.
    Requires valid session authentication.
    Redirects to login page if unauthorized HTML request.
    """

    @functools.wraps(f)
    def decorated(*args, **kwargs):
        # Check Session
        if session.get("admin_logged_in"):
            return f(*args, **kwargs)

        # If Unauthorized
        # If it's a browser requesting a page, redirect to login
        if request.accept_mimetypes.accept_html and not request.is_json:
            return redirect(url_for("admin_login"))

        return jsonify({"success": False, "error": "Unauthorized"}), 401

    return decorated


from routes.presence_routes import create_presence_blueprint  # noqa: E402

app.register_blueprint(
    create_presence_blueprint(database, presence_service, admin_required)
)

from routes.camera_routes import create_camera_blueprint  # noqa: E402

app.register_blueprint(create_camera_blueprint(camera))
app.register_blueprint(
    create_nfc_blueprint(nfc_service, database, admin_required, limiter)
)

from routes.security_routes import create_security_blueprint  # noqa: E402
from routes.diagnostics_routes import create_diagnostics_blueprint  # noqa: E402

app.register_blueprint(
    create_security_blueprint(
        security_service, database, admin_required, presence_service.gate
    )
)
app.register_blueprint(
    create_diagnostics_blueprint(rfid_reader, presence_service, admin_required)
)

from routes.uhf_recording_routes import create_uhf_recording_blueprint  # noqa: E402
from utils.uhf_recorder import UHFRecorder, app_version  # noqa: E402

_app_version = []  # filled on the first recording: git describe is a subprocess


def _recording_meta() -> dict:
    if not _app_version:
        _app_version.append(app_version(os.path.dirname(os.path.abspath(__file__))))
    return {
        "app_version": _app_version[0],
        "python": platform.python_version(),
        "machine": platform.machine(),
        "config": {k: v for k, v in app.config.items() if k.startswith("RFID_")},
    }


uhf_recorder = UHFRecorder(
    os.path.join(app.instance_path, "calibration"),
    getattr(rfid_reader, "readers", [rfid_reader]),
    database.get_tool_tags,
    _recording_meta,
)
rack_activity.add_listener(uhf_recorder.on_activity)
app.register_blueprint(
    create_uhf_recording_blueprint(
        uhf_recorder,
        experiment_mode,
        station,
        database,
        lambda pin: check_password_hash(ADMIN_PIN_HASH, pin),
        admin_required,
        limiter,
        (
            presence_service.shadow
            if presence_service.shadow_acts
            else presence_service.monitor
        ).limit_for,
    )
)

from routes.admin_face_routes import create_admin_face_blueprint  # noqa: E402
from utils.admin_face import build_face_auth, log_pin_login  # noqa: E402

face_auth = build_face_auth(app, camera, beep=rfid_reader.beep)

from utils.photo_capture import build_photo_capture  # noqa: E402
from routes.register_photo_routes import create_register_photo_blueprint  # noqa: E402

photo_capture = build_photo_capture(app, camera, beep=rfid_reader.beep)
app.register_blueprint(
    create_register_photo_blueprint(photo_capture, limiter, admin_required)
)
app.register_blueprint(
    create_admin_face_blueprint(
        face_auth,
        admin_required,
        limiter,
        session_seconds=60 * app.config.get("FACE_SESSION_MINUTES", 15),
    )
)


@app.before_request
def expire_face_admin_session():
    """End a face-login admin session at its deadline (see admin_face_routes)."""
    until = session.get("admin_until")
    if until is not None and experiment_mode.is_active():
        # Experiment mode: the admin stays logged in until it ends.
        session["admin_until"] = time.time() + 60 * app.config.get(
            "FACE_SESSION_MINUTES", 15
        )
    elif until is not None and time.time() > until:
        for key in ("admin_logged_in", "admin_name", "admin_until"):
            session.pop(key, None)


from routes.station_routes import create_station_blueprint  # noqa: E402

app.register_blueprint(
    create_station_blueprint(
        database,
        station,
        admin_required,
        alarm_overlay_seconds=app.config.get("ALARM_OVERLAY_SECONDS", 30),
    )
)

from routes.phone_routes import create_phone_blueprint, save_phone  # noqa: E402
from utils.phone_login import PhoneLogin  # noqa: E402

phone_login = PhoneLogin()
app.register_blueprint(
    create_phone_blueprint(
        database, station, phone_login, admin_required, limiter, csrf, app.config
    )
)

from routes.admin_routes import create_admin_blueprint  # noqa: E402
from routes.pwa_routes import create_pwa_blueprint  # noqa: E402

app.register_blueprint(create_pwa_blueprint())

app.register_blueprint(
    create_admin_blueprint(
        database,
        presence_service,
        camera,
        admin_required,
        app.config["ALLOWED_EXTENSIONS"],
    )
)

from routes.roster_routes import create_roster_blueprint  # noqa: E402

app.register_blueprint(create_roster_blueprint(database, admin_required))

from routes.analytics_routes import create_analytics_blueprint  # noqa: E402

app.register_blueprint(create_analytics_blueprint(admin_required))

from routes.phone_routes import client_ip  # noqa: E402
from routes.photobooth_routes import create_photobooth_blueprint  # noqa: E402
from utils.phone_login import qr_png  # noqa: E402
from utils.photobooth import build_photobooth  # noqa: E402

photobooth = build_photobooth(app, camera, beep=rfid_reader.beep)
app.register_blueprint(
    create_photobooth_blueprint(
        photobooth, admin_required, limiter, app.config, qr_png, ip_key=client_ip
    )
)


def _serialize_borrow_timestamps(tools_data):
    """Convert datetime timestamps in tool list to JSON-serializable dicts."""
    for tool_info in tools_data:
        bt = tool_info.get("borrow_time")
        if bt is not None and isinstance(bt, datetime):
            tool_info["borrow_time"] = {"_seconds": int(bt.timestamp())}
            # WIB wall clock, for pages that parse dates with UI.parseWib.
            tool_info["borrow_time_wib"] = bt.isoformat()
        due = tool_info.get("due_at")
        if isinstance(due, datetime):
            tool_info["due_at"] = due.isoformat()


# ==================== Template Context ====================


@app.context_processor
def inject_cv_availability():
    """CV_BENCHMARK_AVAILABLE, and on_station (the station screen, not a remote PC/phone)."""
    return {
        "cv_benchmark_available": CV_BENCHMARK_AVAILABLE,
        "on_station": is_station_request(request),
        "experiment_active": experiment_mode.is_active(),
    }


# ==================== Page Routes ====================


@app.route("/")
def index():
    """No landing page: the device is the station; admins go to /admin."""
    return redirect(url_for("station_page"))


@app.route("/register")
@app.route("/daftar")
def register():
    """Registration is admin-only (2026-11-29): old links go to the admin page or the station."""
    if not session.get("admin_logged_in"):
        return redirect(url_for("station_page"))
    raw = request.args.get("student_id", "")
    if raw.isdigit():  # old bind links
        return redirect(url_for("admin_register", student_id=raw))
    return redirect(url_for("admin_register"))


@app.route("/admin/register")
@admin_required
def admin_register():
    """Admin registration: a new student from the roster (NIM, photo, card), or a
    card for an unbound account. Card: KTM, or another card tied to the NIM."""
    enroll_student = None
    raw = request.args.get("student_id", "")
    if raw.isdigit():
        enroll_student = database.get_student_by_id(raw)
    return render_template(
        "register.html",
        enroll_student=enroll_student,
        non_student=False,
        # Off the station the photo comes from this device's camera, not the station's.
        remote_photo=not is_station_request(request),
    )


@app.route("/admin/register/non")
@admin_required
def admin_register_non():
    """Daftar non-mahasiswa: Dosen/Tendik/Lain-lain with name, email, photo, card."""
    return render_template(
        "register.html",
        enroll_student=None,
        non_student=True,
        remote_photo=not is_station_request(request),
    )


@app.route("/admin/nfc-test")
@admin_required
def admin_nfc_test():
    """Web NFC check: what this phone's browser can read. Sends nothing."""
    return render_template("admin_nfc_test.html")


@app.route("/scan")
def scan():
    """Old card-tap page: borrowing and returning now happen at the station."""
    return redirect(url_for("station_page"))


@app.route("/monitor")
def monitor():
    """Tool monitoring page"""
    return render_template("monitor.html")


@app.route("/station")
def station_page():
    """NFC + presence station screen (new design, polls /api/station/state)"""
    return render_template("station.html")


@app.route("/kiosk")
def old_station_page():
    """Old station URL (kept for one release)."""
    return redirect(url_for("station_page"))


@app.route("/admin")
@admin_required
def admin_menu():
    """Admin welcome/menu page"""
    return render_template("admin_welcome.html")


@app.route("/admin/cards")
def admin_cards():
    """Card exceptions now live on the admin registration page."""
    return redirect(url_for("admin_register"))


@app.route("/admin/login")
def admin_login():
    """Admin login page"""
    if session.get("admin_logged_in"):
        return redirect(url_for("admin_menu"))
    return render_template("admin_login.html", on_station=is_station_request(request))


@app.route("/admin/logout")
def admin_logout():
    """Admin logout: back to the station on the station screen, else to the login."""
    session.pop("admin_logged_in", None)
    session.pop("admin_name", None)
    session.pop("admin_until", None)
    if is_station_request(request):
        return redirect(url_for("station_page"))
    return redirect(url_for("admin_login"))


@app.route("/admin/monitor")
@admin_required
def admin_monitor():
    """Admin tool monitoring page with enhanced borrower info"""
    return render_template("admin_monitor.html")


@app.route("/admin/input_tool")
@admin_required
def admin_input_tool():
    """Admin tool registration page"""
    # Remote (admin PC): tags can also come from a reader plugged into that PC.
    return render_template("input_tool.html", remote=not is_station_request(request))


@app.route("/admin/export_history")
@admin_required
def admin_export_history():
    """Placeholder for export history"""
    # Redirecting to new history page logic
    return redirect(url_for("admin_history"))


@app.route("/admin/history")
@admin_required
def admin_history():
    """Admin history and export page"""
    return render_template("admin_history.html")


# ==================== API Routes ====================


@app.route("/api/check_rfid", methods=["GET"])
def check_rfid():
    """
    Check for RFID card (polling endpoint for registration page)
    Returns current UID if available
    """
    try:
        uid = rfid_reader.get_current_uid()
        # The mock has no connection to lose.
        reader_connected = rfid_reader.status().get("connected", True)

        return jsonify(
            {
                "success": True,
                "uid": uid,
                "detected": bool(uid),
                "reader_connected": reader_connected,
            }
        )

    except Exception as e:
        logger.error(f"Error checking RFID: {str(e)}")
        return jsonify({"success": False, "error": "Failed to check RFID"}), 500


class PhoneMissing(Exception):
    """/api/register: no passkey linked for this NIM in this admin browser."""


@app.route("/api/register", methods=["POST"])
@admin_required
@limiter.limit("10 per minute")
def api_register():
    """Register a borrower: all four steps are required (data, face photo, a
    fresh server-side NFC capture, and a phone passkey made through
    /api/admin/phone-link/start while the form was open). Admin only.
    Student: name from the roster, email from the NIM, no phone number.
    kind=non: a non-student (name, email, category, unit from the form) gets
    the "NM…" id reserved by its phone link."""
    try:
        nfc_token = request.form.get("nfc_token", "")
        phone_token = request.form.get("phone_token", "")
        link = phone_login.pending_credential(phone_token, capture_owner())
        phone_error = jsonify(
            success=False,
            error="HP belum terhubung atau sudah kedaluwarsa. Hubungkan HP lagi.",
            phone_missing=True,
        )
        if request.form.get("kind") == "non":
            person, error = parse_non_student(request.form)
            if error:
                return jsonify(success=False, error=error), 400
            if link is None or not link.nim.startswith("NM"):
                return phone_error, 400
            nim = link.nim  # reserved when the phone was linked
            name = person["name"]
            if database.get_student_by_nim(nim):
                return jsonify(
                    success=False,
                    error="Nomor peminjam sudah terpakai. Hubungkan HP lagi.",
                    phone_missing=True,
                ), 409
            student_data = {
                "name": name,
                "nim": nim,
                "email": person["email"],
                "phone": "",
                "profile": {"category": person["category"], "unit": person["unit"]},
            }
        else:
            nim = sanitize_input(request.form.get("nim", ""))
            if not roster.valid_nim(nim):
                return jsonify(
                    success=False, error="NIM harus 8 digit angka dan diawali 133"
                ), 400
            name = roster.name_for(nim)
            if name is None:
                return jsonify(
                    success=False, error=f"NIM {nim} belum ada di Daftar NIM"
                ), 400
            if database.get_student_by_nim(nim):
                return jsonify({"success": False, "error": "NIM sudah terdaftar"}), 400

            student_data = {
                "name": name,
                "nim": nim,
                "email": roster.student_email(nim),
                "phone": "",
            }

        # Face photo taken on the server by the guided capture (a student can
        # never upload one), or uploaded by a remote admin from its own camera
        # (same token). Required, except on a station whose camera is off.
        photo_jpeg = None
        photo_token = request.form.get("photo_token", "")
        remote_admin = not is_station_request(request)
        if photo_capture.available or remote_admin:
            # Peek now, consume only after the account exists, so a failed
            # card read does not cost the student a new photo.
            photo_jpeg = photo_capture.preview(capture_owner(), photo_token)
            if photo_jpeg is None:
                return jsonify(
                    success=False,
                    error="Foto wajah belum diambil atau sudah kedaluwarsa.",
                    photo_missing=True,
                ), 400

        # Create student
        def create_with_card(uid):
            error = card_policy.check_student(uid, nim)
            if error:
                raise NFCCaptureError(error)
            if database.get_student_by_nfc(uid):
                raise NFCCaptureError("Kartu sudah terdaftar")
            if link is None or link.nim != nim:
                raise PhoneMissing
            return database.create_student(dict(student_data, nfc_uid=uid))

        try:
            student = nfc_service.submit(
                capture_owner(), nfc_token, create_with_card, bind=True
            )
        except PhoneMissing:
            return phone_error, 400
        except (NFCCaptureError, ValueError) as exc:
            return jsonify(success=False, error=str(exc)), 409

        # A restored (deleted) account may still hold an old passkey: replaced.
        save_phone(student["student_id"], link.credential)
        db.session.commit()
        phone_login.take_credential(phone_token)

        if photo_jpeg:
            photo_capture.take(capture_owner(), photo_token)
            database.update_student_photo(
                student["student_id"], photo_jpeg, "image/jpeg"
            )

        return jsonify(
            {
                "success": True,
                "message": "Registrasi berhasil!",
                "student": {
                    "student_id": student["student_id"],
                    "name": name,
                    "nim": nim,
                },
            }
        )

    except Exception as e:
        logger.error(f"Error in registration: {str(e)}")
        return jsonify(
            {"success": False, "error": "Terjadi kesalahan saat registrasi"}
        ), 500


@app.route("/api/student/<int:student_id>/photo", methods=["GET"])
def get_student_photo(student_id):
    """Serve student photo from database"""
    try:
        result = database.get_student_photo(str(student_id))
        if result:
            photo_data, mimetype = result
            return Response(photo_data, mimetype=mimetype or "image/jpeg")
        else:
            return jsonify({"success": False, "error": "Photo not found"}), 404
    except Exception as e:
        logger.error(f"Error getting student photo: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


@app.route("/api/scan_student", methods=["POST"])
def scan_student():
    """Fetch student data by RFID UID"""
    try:
        data = request.get_json()
        rfid_uid = data.get("rfid_uid", "")

        if not rfid_uid:
            return jsonify({"success": False, "error": "UID tidak valid"}), 400

        # Get student from database
        student = database.get_student_by_uid(rfid_uid)

        if not student:
            return jsonify(
                {"success": False, "error": "Mahasiswa tidak terdaftar"}
            ), 404

        return jsonify({"success": True, "student": student})

    except Exception as e:
        logger.error(f"Error scanning student: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


@app.route("/api/scan_tool", methods=["POST"])
def scan_tool():
    """Fetch tool data by RFID UID"""
    try:
        data = request.get_json()
        rfid_uid = data.get("rfid_uid", "")

        if not rfid_uid:
            return jsonify({"success": False, "error": "UID tidak valid"}), 400

        # Get tool from database
        tool = database.get_tool_by_uid(rfid_uid)

        if not tool:
            return jsonify({"success": False, "error": "Tool tidak terdaftar"}), 404

        return jsonify({"success": True, "tool": tool})

    except Exception as e:
        logger.error(f"Error scanning tool: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


@app.route("/api/borrow_tool", methods=["POST"])
@limiter.limit("20 per minute")
def borrow_tool():
    """Create borrow transaction (atomic)"""
    try:
        data = request.get_json()
        student_id = data.get("student_id", "")
        tool_id = data.get("tool_id", "")

        if not all([student_id, tool_id]):
            return jsonify({"success": False, "error": "Data tidak lengkap"}), 400

        if not validate_record_id(student_id) or not validate_record_id(tool_id):
            return jsonify({"success": False, "error": "ID tidak valid"}), 400

        # Atomic borrow: validates and writes in a single database transaction
        transaction = database.borrow_tool_atomic(student_id, tool_id)

        return jsonify(
            {
                "success": True,
                "message": "Peminjaman berhasil!",
                "transaction": transaction,
            }
        )

    except ValueError as e:
        # Business logic errors (tool unavailable, already borrowed, etc.)
        return jsonify({"success": False, "error": str(e)}), 400
    except Exception as e:
        logger.error(f"Error borrowing tool: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


@app.route("/api/return_tool", methods=["POST"])
@limiter.limit("20 per minute")
def return_tool():
    """Return a borrowed tool (atomic)"""
    try:
        data = request.get_json()
        student_id = data.get("student_id", "")
        tool_id = data.get("tool_id", "")

        if not all([student_id, tool_id]):
            return jsonify({"success": False, "error": "Data tidak lengkap"}), 400

        if not validate_record_id(student_id) or not validate_record_id(tool_id):
            return jsonify({"success": False, "error": "ID tidak valid"}), 400

        # Atomic return: finds active borrow and updates in a single transaction
        database.return_tool_atomic(student_id, tool_id)

        return jsonify({"success": True, "message": "Pengembalian berhasil!"})

    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except Exception as e:
        logger.error(f"Error returning tool: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


@app.route("/api/transactions", methods=["GET"])
def get_transactions():
    """Get recent transactions"""
    try:
        limit = request.args.get("limit", 5, type=int)
        transactions = database.get_recent_transactions(limit)

        # Convert timestamps to strings for JSON serialization
        for trans in transactions:
            if "borrow_time" in trans and trans["borrow_time"]:
                if isinstance(trans["borrow_time"], datetime):
                    trans["borrow_time"] = trans["borrow_time"].strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
            if "return_time" in trans and trans["return_time"]:
                if isinstance(trans["return_time"], datetime):
                    trans["return_time"] = trans["return_time"].strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
            if "created_at" in trans and trans["created_at"]:
                if isinstance(trans["created_at"], datetime):
                    trans["created_at"] = trans["created_at"].strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )

        return jsonify({"success": True, "transactions": transactions})

    except Exception as e:
        logger.error(f"Error getting transactions: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


@app.route("/api/tools_status", methods=["GET"])
def get_tools_status():
    """Get all tools with their current status and borrower info"""
    try:
        page_limit = request.args.get("limit", default=None, type=int)
        page_offset = request.args.get("offset", default=0, type=int)
        tools_data = database.get_all_tools_with_borrowers(
            include_email=False, limit=page_limit, offset=page_offset
        )
        _serialize_borrow_timestamps(tools_data)

        return jsonify({"success": True, "tools": tools_data})

    except Exception as e:
        logger.error(f"Error getting tools status: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


# ==================== Debug/Development Routes ====================
# Only registered in development mode to prevent misuse in production


if app.config.get("DEBUG"):

    @app.route("/debug/scan", methods=["GET"])
    def debug_scan():
        """Debug endpoint to simulate RFID scan (development only)"""
        uid = request.args.get("uid", "")

        if uid:
            rfid_reader.simulate_scan(uid)
            return jsonify(
                {
                    "success": True,
                    "message": f"Simulated scan of UID: {uid}",
                    "uid": uid,
                }
            )
        else:
            return jsonify({"success": False, "error": "No UID provided"}), 400

    @app.route("/debug/presence", methods=["GET"])
    def debug_presence():
        """Debug endpoint to set which tags are in the field (mock reader only)"""
        if not hasattr(rfid_reader, "set_present"):
            return jsonify({"success": False, "error": "Not the mock reader"}), 400
        epcs = [e.strip() for e in request.args.get("epcs", "").split(",") if e.strip()]
        rfid_reader.set_present(epcs)
        return jsonify({"success": True, "epcs": epcs})

    @app.route("/debug/station/identify", methods=["GET"])
    def debug_station_identify():
        """Debug endpoint: start a station session for a student as if the card
        and both head turns had passed (development only)"""
        student = None
        raw = request.args.get("student_id", "")
        if raw.isdigit():
            student = database.get_student_by_id(raw)
        if student is None:
            return jsonify({"success": False, "error": "Student not found"}), 404
        if not station.start_session(student):
            return jsonify({"success": False, "error": "Session already running"}), 409
        return jsonify({"success": True, "student_id": student["student_id"]})

    @app.route("/debug/clear", methods=["GET"])
    def debug_clear():
        """Debug endpoint to clear RFID (development only)"""
        rfid_reader.clear()
        return jsonify({"success": True, "message": "RFID cleared"})

    logger.info("Debug routes registered (development mode)")
else:
    logger.info("Debug routes DISABLED (production mode)")


# ==================== Admin API Endpoints ====================


@app.route("/api/admin/login", methods=["POST"])
@limiter.limit("5 per minute")
def api_admin_login():
    """Verify admin PIN and create session"""
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"success": False, "error": "Payload JSON tidak valid"}), 400
        pin = data.get("pin", "")

        if isinstance(pin, str) and check_password_hash(ADMIN_PIN_HASH, pin):
            log_pin_login(True)
            session["admin_logged_in"] = True
            session.pop("admin_name", None)
            session.pop("admin_until", None)
            session.permanent = True  # PERMANENT_SESSION_LIFETIME
            return jsonify({"success": True, "message": "Login successful"})

        log_pin_login(False)
        return jsonify({"success": False, "error": "PIN salah"}), 401

    except Exception as e:
        logger.error(f"Error in admin login: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


@app.route("/api/admin/tools_status", methods=["GET"])
@admin_required
def get_admin_tools_status():
    """Get all tools with enhanced borrower info for admin"""
    try:
        page_limit = request.args.get("limit", default=None, type=int)
        page_offset = request.args.get("offset", default=0, type=int)
        tools_data = database.get_all_tools_with_borrowers(
            include_email=True, limit=page_limit, offset=page_offset
        )
        _serialize_borrow_timestamps(tools_data)
        # Per-reader read rates when several readers cover the rack.
        sightings = getattr(rfid_reader, "sightings", None)

        return jsonify(
            {
                "success": True,
                "tools": tools_data,
                "readers": sightings() if sightings else None,
            }
        )

    except Exception as e:
        logger.error(f"Error getting admin tools status: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


@app.route("/api/admin/send_warning_email", methods=["POST"])
@admin_required
@limiter.limit("5 per minute")
def send_warning_email():
    """Send warning email to student about tool return"""
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"success": False, "error": "Payload JSON tidak valid"}), 400

        # Validate required fields
        required_fields = ["student_name", "student_email", "tool_name", "borrow_date"]
        for field in required_fields:
            if field not in data:
                return jsonify(
                    {"success": False, "error": f"Missing field: {field}"}
                ), 400

        student_name = data["student_name"]
        student_email = data["student_email"]
        tool_name = data["tool_name"]
        borrow_date = data["borrow_date"]

        # Calculate borrow duration and format date for email
        try:
            borrow_dt = datetime.fromisoformat(borrow_date.replace("Z", "+00:00"))
            # Make comparison timezone-naive
            borrow_naive = borrow_dt.replace(tzinfo=None)
            duration_days = (datetime.now() - borrow_naive).days
            duration_text = f"{duration_days} hari" if duration_days > 0 else "hari ini"
            # Format date nicely for email body
            borrow_date_display = borrow_naive.strftime("%d-%m-%Y pukul %H:%M")
        except (ValueError, TypeError):
            duration_text = "beberapa waktu lalu"
            borrow_date_display = borrow_date

        # Create email message
        subject = "[Lab Fabrikasi ITB] Peringatan Pengembalian Alat"

        body = f"""Kepada Yth. {student_name},

Kami ingin mengingatkan bahwa alat berikut masih tercatat dalam status peminjaman atas nama Anda:

Nama Alat: {tool_name}
Dipinjam sejak: {borrow_date_display}
Durasi peminjaman: {duration_text}

Mohon untuk segera mengembalikan alat tersebut ke Lab Fabrikasi pada jam operasional.

Apabila alat sudah dikembalikan, mohon abaikan email ini. Jika terdapat kendala atau pertanyaan, silakan hubungi petugas lab.

Terima kasih atas perhatian dan kerjasamanya.

Salam,
Tim Lab Fabrikasi
Teknik Fisika ITB

---
Email ini dikirim secara otomatis oleh sistem monitoring Lab Fabrikasi.
"""

        # Send email
        msg = Message(
            subject=subject,
            sender=("Lab Fabrikasi Teknik Fisika ITB", app.config["MAIL_USERNAME"]),
            recipients=[student_email],
            body=body,
        )

        try:
            mail.send(msg)
        except Exception as exc:  # SMTP/network errors vary
            log_email("manual", student_email, student_name, tool_name, exc)
            raise
        log_email("manual", student_email, student_name, tool_name)

        logger.info(f"Warning email sent to ***@*** for tool {tool_name}")

        return jsonify({"success": True, "message": "Email berhasil dikirim"})

    except Exception as e:
        logger.error(f"Error sending warning email: {str(e)}")
        return jsonify(
            {"success": False, "error": f"Gagal mengirim email: {str(e)}"}
        ), 500


@app.route("/api/admin/send_export_email", methods=["POST"])
@admin_required
@limiter.limit("3 per minute")
def send_export_email():
    """Send export file via email"""
    # Maximum records to export (prevent memory issues)
    MAX_EXPORT_RECORDS = 10000

    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"success": False, "error": "Payload JSON tidak valid"}), 400

        # Validate required fields
        if not data or "email" not in data:
            return jsonify({"success": False, "error": "Email tidak boleh kosong"}), 400

        recipient_email = data["email"].strip()

        # Basic email validation
        if (
            not recipient_email
            or "@" not in recipient_email
            or "." not in recipient_email
        ):
            return jsonify({"success": False, "error": "Format email tidak valid"}), 400

        # Get date range
        start_str = data.get("start_date")
        end_str = data.get("end_date")

        start_date = None
        end_date = None

        # Parse dates
        if start_str:
            try:
                start_date = datetime.strptime(start_str, "%Y-%m-%d")
            except ValueError:
                return jsonify(
                    {"success": False, "error": "Format tanggal mulai tidak valid"}
                ), 400

        if end_str:
            try:
                end_date = datetime.strptime(end_str, "%Y-%m-%d")
                end_date = end_date.replace(hour=23, minute=59, second=59)
            except ValueError:
                return jsonify(
                    {"success": False, "error": "Format tanggal akhir tidak valid"}
                ), 400

        # Get transactions
        transactions = database.get_transactions_filtered(start_date, end_date)

        # Check if dataset is too large
        record_count = len(transactions)
        if record_count > MAX_EXPORT_RECORDS:
            return jsonify(
                {
                    "success": False,
                    "error": f"Dataset terlalu besar ({record_count:,} records). "
                    f"Maksimal export adalah {MAX_EXPORT_RECORDS:,} records. "
                    f"Harap persempit rentang tanggal.",
                }
            ), 400

        if record_count == 0:
            return jsonify(
                {
                    "success": False,
                    "error": "Tidak ada data untuk diekspor pada rentang tanggal yang dipilih.",
                }
            ), 400

        # Generate Excel file in memory
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Riwayat Peminjaman"

        # Header
        headers = [
            "ID",
            "Nama Mahasiswa",
            "NIM",
            "Alat",
            "Kategori",
            "Waktu Pinjam",
            "Waktu Kembali",
            "Status",
        ]
        ws.append(headers)

        # Data
        for t in transactions:
            # Format dates for Excel
            b_time = (
                t["borrow_time"].strftime("%Y-%m-%d %H:%M:%S")
                if t["borrow_time"]
                else ""
            )
            r_time = (
                t["return_time"].strftime("%Y-%m-%d %H:%M:%S")
                if t["return_time"]
                else ""
            )

            ws.append(
                [
                    t["id"],
                    t["student_name"],
                    t["student_nim"],
                    t["tool_name"],
                    t["tool_category"],
                    b_time,
                    r_time,
                    t["status"],
                ]
            )

        # Auto-adjust column widths
        for column in ws.columns:
            max_length = 0
            column = [cell for cell in column]
            for cell in column:
                max_length = max(max_length, len(str(cell.value)))
            adjusted_width = max_length + 2
            ws.column_dimensions[column[0].column_letter].width = adjusted_width

        # Save to BytesIO
        excel_file = io.BytesIO()
        wb.save(excel_file)
        excel_file.seek(0)

        # Prepare email
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"rekap_peminjaman_{timestamp}.xlsx"

        # Format date range for email subject/body
        date_range_text = ""
        if start_date and end_date:
            date_range_text = f" ({start_date.strftime('%d-%m-%Y')} s/d {end_date.strftime('%d-%m-%Y')})"
        elif start_date:
            date_range_text = f" (mulai {start_date.strftime('%d-%m-%Y')})"
        elif end_date:
            date_range_text = f" (sampai {end_date.strftime('%d-%m-%Y')})"

        subject = "Laporan Rekap Peminjaman Lab Fabrikasi Teknik Fisika ITB"

        body = f"""Berikut terlampir laporan rekap peminjaman alat Lab Fabrikasi{date_range_text}.

Total transaksi: {record_count:,} records

File terlampir: {filename}

Terima kasih.

---
Email ini dikirim secara otomatis oleh sistem monitoring Lab Fabrikasi.
"""

        # Create message
        msg = Message(
            subject=subject,
            sender=("Lab Fabrikasi Teknik Fisika ITB", app.config["MAIL_USERNAME"]),
            recipients=[recipient_email],
            body=body,
        )

        # Attach Excel file
        msg.attach(
            filename,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            excel_file.read(),
        )

        # Send email
        mail.send(msg)

        logger.info(f"Export email sent to ***@*** with {record_count} records")

        return jsonify(
            {"success": True, "message": f"Email berhasil dikirim ke {recipient_email}"}
        )

    except Exception as e:
        logger.error(f"Error sending export email: {str(e)}")
        return jsonify(
            {"success": False, "error": f"Gagal mengirim email: {str(e)}"}
        ), 500


@app.route("/api/admin/tools", methods=["POST"])
@admin_required
def add_tool():
    """Add new tool"""
    try:
        if request.is_json:
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return (
                    jsonify({"success": False, "error": "Payload JSON tidak valid"}),
                    400,
                )
        else:
            data = request.form

        name = sanitize_input(data.get("name", ""))
        rfid_uid = data.get("rfid_uid", "")
        category = sanitize_input(data.get("category", "Uncategorized"))

        if not all([name, rfid_uid]):
            return jsonify(
                {"success": False, "error": "Nama alat dan UID harus diisi"}
            ), 400

        # Check if UID already exists
        existing_tool = database.get_tool_by_uid(rfid_uid)
        if existing_tool:
            return jsonify({"success": False, "error": "UID RFID sudah terdaftar"}), 400

        # Check if tool name already exists (case-insensitive)
        existing_name = database.get_tool_by_name(name)
        if existing_name:
            return jsonify(
                {
                    "success": False,
                    "error": f"Alat dengan nama '{name}' sudah terdaftar. Gunakan nama yang berbeda.",
                }
            ), 400

        tool_data = {
            "name": name,
            "rfid_uid": rfid_uid,
            "category": category,
            "status": "available",
        }

        # Create tool
        tool = database.create_tool(tool_data)

        # Handle photo upload if present (multipart/form-data)
        if request.files.get("photo"):
            # Placeholder for tool photo logic if needed later
            pass

        # Clear RFID reader after successful registration
        rfid_reader.clear()

        return jsonify(
            {"success": True, "message": "Alat berhasil ditambahkan", "tool": tool}
        )

    except Exception as e:
        logger.error(f"Error adding tool: {str(e)}")
        return jsonify(
            {"success": False, "error": "Terjadi kesalahan saat menambah alat"}
        ), 500


@app.route("/api/rfid/status", methods=["GET"])
def rfid_status():
    """Reader mode and connection state (for bring-up and health checks)."""
    return jsonify({"success": True, **rfid_reader.status()})


@app.route("/api/devices/status", methods=["GET"])
def devices_status():
    """Reader and camera state for the station header (no secrets, no PII)."""
    return jsonify(
        {
            "success": True,
            "reader": rfid_reader.status(),
            "camera": camera.status(),
            "nfc": nfc_reader.status(),
        }
    )


@app.route("/api/rfid/clear", methods=["POST"])
def clear_rfid_state():
    """Clear RFID reader state for scan workflow."""
    try:
        rfid_reader.clear()
        return jsonify({"success": True, "message": "RFID state cleared"})
    except Exception as e:
        logger.error(f"Error clearing RFID state: {str(e)}")
        return jsonify({"success": False, "error": "Terjadi kesalahan"}), 500


@app.route("/api/admin/transactions", methods=["GET"])
@admin_required
def get_admin_transactions():
    """Get filtered transactions for data table"""
    try:
        start_str = request.args.get("start_date")
        end_str = request.args.get("end_date")

        start_date = None
        end_date = None

        # Parse start date with error handling
        if start_str:
            try:
                start_date = datetime.strptime(start_str, "%Y-%m-%d")
            except ValueError:
                return jsonify(
                    {
                        "success": False,
                        "error": "Format tanggal mulai tidak valid. Gunakan format YYYY-MM-DD",
                    }
                ), 400

        # Parse end date with error handling
        if end_str:
            try:
                end_date = datetime.strptime(end_str, "%Y-%m-%d")
                # Set to end of day
                end_date = end_date.replace(hour=23, minute=59, second=59)
            except ValueError:
                return jsonify(
                    {
                        "success": False,
                        "error": "Format tanggal akhir tidak valid. Gunakan format YYYY-MM-DD",
                    }
                ), 400

        # Database handler handles None as "no filter"
        transactions = database.get_transactions_filtered(start_date, end_date)

        # Serialize dates
        for trans in transactions:
            if isinstance(trans["borrow_time"], datetime):
                trans["borrow_time"] = trans["borrow_time"].strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
            if isinstance(trans["return_time"], datetime):
                trans["return_time"] = trans["return_time"].strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
            if isinstance(trans.get("due_at"), datetime):
                trans["due_at"] = trans["due_at"].strftime("%Y-%m-%d %H:%M:%S")

        return jsonify({"success": True, "data": transactions})

    except Exception as e:
        logger.error(f"Error fetching admin transactions: {str(e)}")
        return jsonify(
            {"success": False, "error": "Terjadi kesalahan loading data"}
        ), 500


@app.route("/api/admin/export", methods=["GET"])
@admin_required
def export_history():
    """Export transaction history with size limit protection"""
    # Maximum records to export (prevent memory issues)
    MAX_EXPORT_RECORDS = 10000

    try:
        fmt = request.args.get("format", "csv")
        start_str = request.args.get("start_date")
        end_str = request.args.get("end_date")

        start_date = None
        end_date = None

        # Parse start date with error handling
        if start_str:
            try:
                start_date = datetime.strptime(start_str, "%Y-%m-%d")
            except ValueError:
                return jsonify(
                    {"success": False, "error": "Format tanggal mulai tidak valid"}
                ), 400

        # Parse end date with error handling
        if end_str:
            try:
                end_date = datetime.strptime(end_str, "%Y-%m-%d")
                end_date = end_date.replace(hour=23, minute=59, second=59)
            except ValueError:
                return jsonify(
                    {"success": False, "error": "Format tanggal akhir tidak valid"}
                ), 400

        transactions = database.get_transactions_filtered(start_date, end_date)

        # Check if dataset is too large
        record_count = len(transactions)
        if record_count > MAX_EXPORT_RECORDS:
            return jsonify(
                {
                    "success": False,
                    "error": f"Dataset terlalu besar ({record_count:,} records). "
                    f"Maksimal export adalah {MAX_EXPORT_RECORDS:,} records. "
                    f"Harap persempit rentang tanggal.",
                }
            ), 400

        # Log export activity
        logger.info(f"Exporting {record_count} transactions as {fmt.upper()}")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"rekap_peminjaman_{timestamp}"

        if fmt == "xlsx":
            # Excel Export
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Riwayat Peminjaman"

            # Header
            headers = [
                "ID",
                "Nama Mahasiswa",
                "NIM",
                "Alat",
                "Kategori",
                "Waktu Pinjam",
                "Waktu Kembali",
                "Status",
            ]
            ws.append(headers)

            # Data
            for t in transactions:
                # Format dates for Excel
                b_time = (
                    t["borrow_time"].strftime("%Y-%m-%d %H:%M:%S")
                    if t["borrow_time"]
                    else ""
                )
                r_time = (
                    t["return_time"].strftime("%Y-%m-%d %H:%M:%S")
                    if t["return_time"]
                    else ""
                )

                ws.append(
                    [
                        t["id"],
                        t["student_name"],
                        t["student_nim"],
                        t["tool_name"],
                        t["tool_category"],
                        b_time,
                        r_time,
                        t["status"],
                    ]
                )

            # Auto-adjust column widths (simple)
            for column in ws.columns:
                max_length = 0
                column = [cell for cell in column]
                for cell in column:
                    max_length = max(max_length, len(str(cell.value)))
                adjusted_width = max_length + 2
                ws.column_dimensions[column[0].column_letter].width = adjusted_width

            out = io.BytesIO()
            wb.save(out)
            out.seek(0)

            return send_file(
                out,
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                as_attachment=True,
                download_name=f"{filename}.xlsx",
            )

        else:
            # CSV Export (Default)
            si = io.StringIO()
            cw = csv.writer(si)

            # Header
            cw.writerow(
                [
                    "ID",
                    "Nama Mahasiswa",
                    "NIM",
                    "Alat",
                    "Kategori",
                    "Waktu Pinjam",
                    "Waktu Kembali",
                    "Status",
                ]
            )

            # Data
            for t in transactions:
                b_time = (
                    t["borrow_time"].strftime("%Y-%m-%d %H:%M:%S")
                    if t["borrow_time"]
                    else ""
                )
                r_time = (
                    t["return_time"].strftime("%Y-%m-%d %H:%M:%S")
                    if t["return_time"]
                    else ""
                )

                cw.writerow(
                    [
                        t["id"],
                        t["student_name"],
                        t["student_nim"],
                        t["tool_name"],
                        t["tool_category"],
                        b_time,
                        r_time,
                        t["status"],
                    ]
                )

            output = io.BytesIO(si.getvalue().encode("utf-8"))
            return send_file(
                output,
                mimetype="text/csv",
                as_attachment=True,
                download_name=f"{filename}.csv",
            )

    except Exception as e:
        logger.error(f"Error exporting history: {str(e)}")
        return jsonify(
            {"success": False, "error": "Terjadi kesalahan saat export"}
        ), 500


# ==================== Error Handlers ====================


@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors -- redirect to homepage"""
    return redirect(url_for("index"))


@app.errorhandler(500)
def internal_error(error):
    """Handle 500 errors"""
    logger.error(f"Internal error: {str(error)}")
    return jsonify({"success": False, "error": "Terjadi kesalahan server"}), 500


# ==================== Main ====================

# Cleanup handler for graceful shutdown


def cleanup():
    """Cleanup resources on application shutdown"""
    loan_reminders.stop()
    security_service.stop()
    nfc_reader.stop()
    rfid_reader.stop()
    presence_service.stop()
    camera.stop()


atexit.register(cleanup)

if __name__ == "__main__":
    # Run the application
    # For production, use gunicorn or similar WSGI server
    app.run(host="0.0.0.0", port=5000, debug=app.config["DEBUG"])
