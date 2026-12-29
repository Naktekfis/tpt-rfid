"""
Helper utility functions for the RFID Workshop Tool Monitoring System
"""

import uuid
from datetime import datetime, timezone, timedelta
from flask import request as flask_request
from flask_limiter.util import get_remote_address
from werkzeug.utils import secure_filename

LOCAL_ADDRS = ("127.0.0.1", "::1")
# Set by `tailscale serve` (or any reverse proxy) on the way to gunicorn on loopback.
PROXY_HEADERS = ("X-Forwarded-For", "Tailscale-User-Login")


def is_station_request(request):
    """True only for the station's own browser: loopback with no proxy header.

    A remote admin reaching gunicorn through `tailscale serve` also arrives
    from loopback, but with a proxy header. Faking a header only turns the station
    into "remote", so trusting its presence is safe.
    """
    return request.remote_addr in LOCAL_ADDRS and not any(
        h in request.headers for h in PROXY_HEADERS
    )


def end_admin_session(session):
    """Sign the admin out; the rest of the browser session stays."""
    for key in ("admin_logged_in", "admin_name", "admin_until"):
        session.pop(key, None)


# Indonesia Timezone - WIB (Western Indonesia Time) = UTC+7
WIB_OFFSET = timedelta(hours=7)


def get_wib_time():
    """
    Get current time in WIB (UTC+7)

    Returns:
        datetime: Current time in WIB timezone
    """
    return datetime.now(timezone(WIB_OFFSET)).replace(tzinfo=None)


def utc_to_wib(utc_datetime):
    """
    Convert UTC datetime to WIB (UTC+7)

    Args:
        utc_datetime: datetime object in UTC (can be naive or aware)

    Returns:
        datetime: datetime in WIB timezone (naive)
    """
    if utc_datetime is None:
        return None

    # If naive datetime, assume it's UTC
    if utc_datetime.tzinfo is None:
        utc_datetime = utc_datetime.replace(tzinfo=timezone.utc)

    # Convert to WIB
    wib_datetime = utc_datetime.astimezone(timezone(WIB_OFFSET))

    # Return as naive datetime (remove timezone info for consistency)
    return wib_datetime.replace(tzinfo=None)


def wib_to_utc(wib_datetime):
    """
    Convert WIB datetime to UTC

    Args:
        wib_datetime: datetime object in WIB (naive)

    Returns:
        datetime: datetime in UTC timezone (naive)
    """
    if wib_datetime is None:
        return None

    # Add WIB timezone info
    wib_aware = wib_datetime.replace(tzinfo=timezone(WIB_OFFSET))

    # Convert to UTC
    utc_datetime = wib_aware.astimezone(timezone.utc)

    # Return as naive datetime
    return utc_datetime.replace(tzinfo=None)


def allowed_file(filename, allowed_extensions):
    """
    Check if file has an allowed extension

    Args:
        filename (str): Name of the file to check
        allowed_extensions (set): Set of allowed extensions

    Returns:
        bool: True if file extension is allowed, False otherwise
    """
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_extensions


def generate_unique_filename(original_filename):
    """
    Generate a unique filename using UUID to prevent collisions

    Args:
        original_filename (str): Original filename

    Returns:
        str: Unique filename with UUID prefix
    """
    # Secure the filename to prevent directory traversal attacks
    filename = secure_filename(original_filename)

    # Get file extension
    ext = filename.rsplit(".", 1)[1].lower() if "." in filename else ""

    # Generate unique filename with timestamp and UUID
    unique_id = uuid.uuid4().hex[:8]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    return f"{timestamp}_{unique_id}.{ext}" if ext else f"{timestamp}_{unique_id}"


def format_timestamp(timestamp):
    """
    Format a datetime timestamp to readable string

    Args:
        timestamp: datetime object

    Returns:
        str: Formatted timestamp string
    """
    if timestamp:
        if isinstance(timestamp, datetime):
            return timestamp.strftime("%Y-%m-%d %H:%M:%S")
    return ""


def validate_nim(nim):
    """
    Validate NIM (Student ID Number) format: exactly 8 digits (ITB)

    Args:
        nim (str): Student ID number to validate

    Returns:
        bool: True if valid, False otherwise
    """
    if not nim:
        return False

    # Remove whitespace
    nim = nim.strip()

    # ITB NIM: exactly 8 digits
    return len(nim) == 8 and nim.isdigit() and nim.isascii()


def validate_record_id(record_id):
    """
    Validate a database record ID (integer or string representation).

    Args:
        record_id: Record ID to validate (str or int)

    Returns:
        bool: True if valid, False otherwise
    """
    if record_id is None:
        return False

    # Convert to string for validation
    record_id_str = str(record_id).strip()

    if not record_id_str:
        return False

    # Must be a positive integer
    try:
        val = int(record_id_str)
        return val > 0
    except (ValueError, TypeError):
        return False


def sanitize_input(text):
    """Trim and drop control characters. No HTML escaping: output is escaped where it is rendered."""
    if not text:
        return ""
    return "".join(c for c in text if c.isprintable() or c in "\t").strip()


def client_ip() -> str:
    # CF-Connecting-IP is trusted only from cloudflared on this host; a LAN client could forge it.
    if flask_request.remote_addr in LOCAL_ADDRS:
        return flask_request.headers.get("CF-Connecting-IP") or get_remote_address()
    return get_remote_address()
