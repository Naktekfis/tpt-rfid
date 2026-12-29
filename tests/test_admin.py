import io

import openpyxl
import pytest

from tests.conftest import TEST_PIN


def test_login_wrong_pin(client):
    resp = client.post("/api/admin/login", json={"pin": "000000"})
    assert resp.status_code == 401
    assert resp.get_json()["success"] is False


def test_login_invalid_payload(client):
    resp = client.post("/api/admin/login", data="nope")
    assert resp.status_code == 400


def test_admin_api_requires_session(client):
    resp = client.get("/api/admin/tools_status")
    assert resp.status_code == 401
    # NOTE: a browser-style request (accepts HTML) is redirected instead.
    resp = client.get("/api/admin/tools_status", headers={"Accept": "text/html"})
    assert resp.status_code == 302


def test_login_success_grants_access(admin_client, tool):
    resp = admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True

    resp = admin_client.get("/api/admin/tools_status")
    assert resp.status_code == 200
    assert len(resp.get_json()["tools"]) == 1
    assert resp.get_json()["readers"] is None  # mock: one reader, no per-reader rates
    assert admin_client.get("/admin").status_code == 200
    # Logged-in users hitting the login page are redirected to /admin.
    assert admin_client.get("/admin/login").status_code == 302


def test_logout_clears_session(admin_client):
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    assert admin_client.get("/admin/logout").status_code == 302
    assert admin_client.get("/admin").status_code == 401


def test_default_pin_when_not_configured(client, monkeypatch):
    import app as app_module
    from werkzeug.security import generate_password_hash

    # Same fallback app.py applies at import when ADMIN_PIN_HASH is unset.
    default = app_module.app.config["DEFAULT_ADMIN_PIN"]
    monkeypatch.setattr(app_module, "ADMIN_PIN_HASH", generate_password_hash(default))
    assert default == "133133"
    resp = client.post("/api/admin/login", json={"pin": "133133"})
    assert resp.status_code == 200


def test_login_non_string_pin(admin_client):
    resp = admin_client.post("/api/admin/login", json={"pin": 424242})
    assert resp.status_code == 401


def test_set_env_value_replaces_and_quotes(tmp_path):
    import sys
    from pathlib import Path

    from dotenv import dotenv_values

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from set_admin_pin import set_env_value

    from werkzeug.security import check_password_hash, generate_password_hash

    h = generate_password_hash("424242")
    text = "SECRET_KEY=x\nADMIN_PIN_HASH=old\nADMIN_PIN_HASH=older\n"
    env = tmp_path / ".env"
    env.write_text(set_env_value(text, "ADMIN_PIN_HASH", h))
    values = dotenv_values(env)
    assert values["SECRET_KEY"] == "x"
    assert check_password_hash(values["ADMIN_PIN_HASH"], "424242")
    assert env.read_text().count("ADMIN_PIN_HASH") == 1


@pytest.mark.parametrize(
    "pin, ok", [("424242", True), ("42424", False), ("42424242", False), ("42424a", False), ("４２４２４２", False)]
)
def test_set_admin_pin_takes_what_the_station_keypad_can_type(tmp_path, monkeypatch, pin, ok):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import set_admin_pin

    env = tmp_path / ".env"
    monkeypatch.setattr(sys, "argv", ["set_admin_pin.py", str(env)])
    monkeypatch.setattr(set_admin_pin.getpass, "getpass", lambda prompt: pin)
    assert (set_admin_pin.main() == 0) is ok and env.exists() is ok


def test_history_export_cells_cannot_be_read_as_formulas(admin_client, database, tool):
    student = database.create_student(
        {"name": "=1+1", "nim": "13300009", "email": "x@example.com", "phone": "", "rfid_uid": None}
    )
    database.borrow_tool_atomic(student["student_id"], tool["tool_id"])
    assert admin_client.post("/api/admin/login", json={"pin": "424242"}).status_code == 200
    text = admin_client.get("/api/admin/export?format=csv").get_data(as_text=True)
    assert "'=1+1" in text and ",=1+1" not in text
    book = openpyxl.load_workbook(
        io.BytesIO(admin_client.get("/api/admin/export?format=xlsx").data)
    )
    cell = book.active["B2"]
    assert cell.value == "'=1+1" and cell.data_type == "s"
