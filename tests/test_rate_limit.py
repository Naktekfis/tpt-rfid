import pytest
from werkzeug.security import generate_password_hash

import app as app_module


@pytest.fixture()
def limited_client(client):
    app_module.limiter.enabled = True
    app_module.limiter.reset()
    yield client
    app_module.limiter.reset()
    app_module.limiter.enabled = False


def test_polling_endpoints_are_not_limited(limited_client):
    """The scan page polls /api/station/state every second from one IP."""
    for _ in range(120):
        assert limited_client.get("/api/station/state").status_code == 200


def test_admin_login_still_limited(limited_client):
    codes = [
        limited_client.post("/api/admin/login", json={"pin": "000000"}).status_code
        for _ in range(6)
    ]
    assert codes[:5] == [401] * 5
    assert codes[5] == 429


def test_sanitize_input_keeps_quotes_and_drops_control_chars():
    from utils.helpers import sanitize_input

    assert sanitize_input("  D'Angelo <b> & \x00co\x07 ") == "D'Angelo <b> & co"


def test_unescape_names_script(tmp_path):
    import sqlite3
    import sys

    sys.path.insert(0, "scripts")
    from unescape_names import unescape_db

    db = str(tmp_path / "t.db")
    con = sqlite3.connect(db)
    for t, cols in [
        ("students", "name"),
        ("roster_students", "name"),
        ("tools", "name"),
        ("tool_types", "name"),
        ("transactions", "student_name, tool_name"),
    ]:
        con.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY, {cols.replace(',', ' TEXT,')} TEXT)")
    con.execute("INSERT INTO students (name) VALUES ('D&#x27;Angelo'), ('Plain')")
    con.execute("INSERT INTO transactions (student_name, tool_name) VALUES ('A &amp; B', 'Obeng')")
    con.commit()
    con.close()
    dry = unescape_db(db)
    assert len(dry["students.name"]) == 1 and len(dry["transactions.student_name"]) == 1
    assert sqlite3.connect(db).execute("SELECT name FROM students").fetchall()[0][0] == "D&#x27;Angelo"
    unescape_db(db, apply=True)
    rows = sqlite3.connect(db).execute("SELECT name FROM students").fetchall()
    assert rows == [("D'Angelo",), ("Plain",)]


def test_login_limit_is_per_cloudflare_client(limited_client):
    def post(ip):
        return limited_client.post(
            "/api/admin/login", json={"pin": "000000"}, headers={"CF-Connecting-IP": ip}
        ).status_code

    assert [post("203.0.113.1") for _ in range(6)][5] == 429
    assert post("203.0.113.2") == 401  # another remote client is not locked out


def test_unknown_url_404(client):
    res = client.get("/api/nope", headers={"Accept": "application/json"})
    assert res.status_code == 404 and res.get_json()["error"] == "Tidak ditemukan"
    assert client.get("/static/nope.js").status_code == 404
    res = client.get("/halaman-nope", headers={"Accept": "text/html"})
    assert res.status_code == 302


def test_wrong_pins_have_a_total_limit_outside_the_station(limited_client, monkeypatch):
    monkeypatch.setattr(app_module, "ADMIN_PIN_HASH", generate_password_hash("424242"))

    def post(ip, pin):
        return limited_client.post(
            "/api/admin/login", json={"pin": pin}, headers={"CF-Connecting-IP": ip},
            environ_base={"REMOTE_ADDR": "10.42.0.1"} if ip is None else {},
        ).status_code

    def remote(i, pin="000000"):
        return limited_client.post(
            "/api/admin/login", json={"pin": pin}, headers={"X-Forwarded-For": "x"},
            environ_base={"REMOTE_ADDR": "10.42.%d.%d" % (i // 200, i % 200 + 1)},
        ).status_code

    assert [remote(i, "424242") for i in range(35)] == [200] * 35  # successes are free
    codes = [remote(100 + i) for i in range(40)]
    assert codes == [401] * 30 + [429] * 10
    assert remote(500, "424242") == 429
    # The station screen is never locked out from outside.
    assert limited_client.post("/api/admin/login", json={"pin": "424242"}).status_code == 200


def test_remote_logins_through_a_local_proxy_leave_the_station_its_tries(
    limited_client, monkeypatch
):
    monkeypatch.setattr(app_module, "ADMIN_PIN_HASH", generate_password_hash("424242"))

    def post(pin, headers=None):
        return limited_client.post(
            "/api/admin/login", json={"pin": pin}, headers=headers or {}
        ).status_code

    proxied = {"X-Forwarded-For": "100.64.0.7"}
    assert [post("000000", proxied) for _ in range(6)] == [401] * 5 + [429]
    assert post("424242") == 200
