import os
import re
import tempfile

# Must be set before `app` is imported (config.py reads env at import time;
# load_dotenv does not override variables that are already set).
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["FLASK_ENV"] = "development"
os.environ["SECRET_KEY"] = "test"
os.environ["RFID_READER_ENABLED"] = "false"  # mock reader, whatever .env says
os.environ["NFC_READER_ENABLED"] = "false"
# Staging tests on the Jetson run beside the live app, which holds the real locks.
os.environ["TPT_RFID_LOCK_DIR"] = tempfile.mkdtemp(prefix="tpt-rfid-test-locks-")
os.environ["CAMERA_ENABLED"] = "false"  # mock camera, whatever .env says
# A separate photobooth host keeps its /pb-only lock under test (the production default is the admin host).
os.environ["PHOTOBOOTH_BASE_URL"] = "https://foto.labfabrikasi-itb.my.id"
os.environ["RFID_PRESENCE_PROFILES"] = ""  # no learned-gap file from tests
os.environ["LOAN_REMINDERS_ENABLED"] = "false"  # never mail real people from tests

import pytest  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

import app as app_module  # noqa: E402
from utils import db  # noqa: E402
from utils.models import RosterStudent  # noqa: E402

# Anchor hrefs open only on navigation. Asset URLs must load locally.
EXTERNAL_ASSET = re.compile(
    r"""(?:\bsrc|<(?!a\s)[a-z][\w:-]*\s[^<>]*?\bhref)\s*=\s*["']\s*(?:https?:)?//"""
    r"""|url\(\s*["']?\s*(?:https?:)?//|@import""",
    re.I,
)

app_module.app.config["TESTING"] = True
app_module.app.config["WTF_CSRF_ENABLED"] = False
app_module.limiter.enabled = False
app_module.presence_service.stop()  # handle rounds inline so tests see results

TEST_PIN = "424242"
app_module.ADMIN_PIN_HASH = generate_password_hash(TEST_PIN)


@pytest.fixture()
def app():
    app_module.nfc_service.capture = None
    app_module.nfc_service.phone.clear()
    app_module.station._to_idle()
    flask_app = app_module.app
    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def database(app):
    return app_module.database


@pytest.fixture()
def student(database):
    return database.create_student(
        {
            "name": "Budi",
            "nim": "12345678",
            "email": "budi@example.com",
            "phone": "08123456789",
            "rfid_uid": "STU-001",
        }
    )


@pytest.fixture()
def tool(database):
    return database.create_tool(
        {"name": "Obeng", "rfid_uid": "TOOL-001", "category": "Hand Tools"}
    )


@pytest.fixture()
def admin_client(client, monkeypatch):
    monkeypatch.setattr(app_module, "ADMIN_PIN_HASH", generate_password_hash(TEST_PIN))
    return client


def add_roster(*nims, name="Sintetis"):
    for nim in nims:
        db.session.add(RosterStudent(nim=nim, name=name))
    db.session.commit()


def admin_session(client):
    with client.session_transaction() as sess:
        sess["admin_logged_in"] = True
        sess["admin_until"] = 9999999999


@pytest.fixture()
def reg_admin(client):
    """Admin session on the station client plus the roster rows the tests register."""
    add_roster("13387654", "13387655", "13311111", "13312345", "13323018")
    admin_session(client)
    return client


def linked_phone(client, nim=None, name="Sintetis"):
    """Phone token of a passkey linked during registration (the WebAuthn
    ceremony itself is covered in test_phone_login.py). nim=None reserves
    the next NM id, as for a non-student."""
    import secrets

    with client.session_transaction() as sess:
        owner = sess.setdefault("nfc_owner", secrets.token_urlsafe(24))
    phone = app_module.phone_login
    nim = nim or app_module.database.next_non_student_id()
    token, _ = phone.start_link(None, owner, nim, name)
    phone.finish_link(
        token,
        dict(
            credential_id=secrets.token_urlsafe(16),
            public_key=b"key",
            sign_count=0,
            transports=None,
            aaguid="",
        ),
    )
    return token
