import re

import pytest

from tests.conftest import TEST_PIN

EXTERNAL = re.compile(
    r"""(?:src|href)\s*=\s*["']\s*(?:https?:)?//|url\(\s*["']?\s*(?:https?:)?//|@import""",
    re.I,
)

PUBLIC = [
    "/monitor",
    "/admin/login",
    "/station",
]
ADMIN = [
    "/admin",
    "/admin/monitor",
    "/admin/students",
    "/admin/security",
    "/admin/input_tool",
    "/admin/history",
    "/admin/analytics",
    "/admin/register",
    "/admin/nfc-test",
]


@pytest.mark.parametrize("path", PUBLIC)
def test_public_pages_render(client, path):
    assert client.get(path).status_code == 200


def test_admin_page_redirects_without_session(client):
    resp = client.get("/admin", headers={"Accept": "text/html"})
    assert resp.status_code == 302
    assert "/admin/login" in resp.headers["Location"]


@pytest.mark.parametrize("path", ["/", "/mahasiswa", "/kiosk"])
def test_old_menus_lead_to_station(client, path):
    resp = client.get(path, follow_redirects=True)
    assert resp.status_code == 200
    assert resp.request.path == "/station"


def test_logout_returns_to_the_station_on_the_station_screen(admin_client):
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    page = admin_client.get("/admin/monitor").get_data(as_text=True)
    assert 'class="knav__item' in page and "/admin/logout" in page
    resp = admin_client.get("/admin/logout")
    assert resp.headers["Location"].endswith("/station")


def test_logout_elsewhere_returns_to_admin_login(admin_client):
    remote = {"REMOTE_ADDR": "10.42.0.1"}
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN}, environ_base=remote)
    resp = admin_client.get("/admin/logout", environ_base=remote)
    assert resp.headers["Location"].endswith("/admin/login")


def test_scan_redirects_to_station(client):
    resp = client.get("/scan")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/station")


@pytest.mark.parametrize("path", ["/register", "/daftar"])
def test_old_register_links_need_an_admin(client, admin_client, path, student):
    resp = client.get(path)
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/station")
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    resp = admin_client.get(path)
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/admin/register")
    resp = admin_client.get(f"{path}?student_id={student['student_id']}")  # old bind links
    assert "/admin/register?student_id=" in resp.headers["Location"]


def test_admin_register_needs_session_and_binds_an_account(client, admin_client, student):
    sid = student["student_id"]
    assert client.get(f"/admin/register?student_id={sid}").status_code == 401
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    html = admin_client.get(f"/admin/register?student_id={sid}").get_data(as_text=True)
    assert "Daftarkan kartu" in html
    assert student["nim"] in html


def test_admin_register_page_shell(admin_client):
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    html = admin_client.get("/admin/register").get_data(as_text=True)
    assert 'class="topbar topbar--admin topbar--station"' in html  # admin shell, not the station bar
    assert 'href="/admin/register"' in html and 'href="/admin/cards"' not in html


def test_admin_cards_redirects_to_registration(admin_client):
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    resp = admin_client.get("/admin/cards")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/admin/register")


def test_home_has_flags_and_no_todo_panel(admin_client):
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    html = admin_client.get("/admin").get_data(as_text=True)
    assert 'id="todo-cta"' not in html and 'id="todo-list"' not in html
    # Order: hero, "tanpa izin" flags, stats, devices; the old Menu list is gone (the header has it).
    assert "menu--dash" not in html
    order = [html.index(m) for m in ('id="hero-title"', 'id="dash-flags"', 'class="stats"', 'id="devices-title"')]
    assert order == sorted(order)


def test_phone_variant_b_is_default_and_c_is_gone(admin_client):
    from pathlib import Path

    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    html = admin_client.get("/admin").get_data(as_text=True)
    assert "<script>document.documentElement.dataset.variant='b';</script>" in html
    assert "variant')!=='a'" not in html
    static = Path(__file__).resolve().parent.parent / "static"
    for f in ("css/phone-native.css", "js/phone-native.js"):
        assert "variant=c" not in (static / f).read_text(encoding="utf-8"), f


def _assert_local(html, path):
    assert 'name="csrf-token"' in html, path
    assert not EXTERNAL.search(html), path
    lower = html.lower()
    assert "tailwind" not in lower, path
    assert "googleapis" not in lower, path


@pytest.mark.parametrize("path", PUBLIC)
def test_public_pages_have_no_external_assets(client, path):
    _assert_local(client.get(path).get_data(as_text=True), path)


def test_admin_pages_have_no_external_assets(admin_client):
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    for path in ADMIN:
        resp = admin_client.get(path)
        assert resp.status_code == 200, path
        _assert_local(resp.get_data(as_text=True), path)


def test_cv_pages_have_no_external_assets(app, client):
    if "cv" not in app.blueprints:
        pytest.skip("CV benchmark blueprint not registered (optional deps)")
    for path in ("/cv/", "/cv/live", "/cv/face-rec"):
        resp = client.get(path)
        assert resp.status_code == 200, path
        _assert_local(resp.get_data(as_text=True), path)


def test_static_css_js_are_local():
    from pathlib import Path

    static = Path(__file__).resolve().parent.parent / "static"
    for f in list(static.glob("css/*.css")) + list(static.glob("js/*.js")):
        text = f.read_text(encoding="utf-8")
        assert not EXTERNAL.search(text), f.name
        assert "http://" not in text and "https://" not in text, f.name
        assert "tailwind" not in text.lower(), f.name


def test_admin_app_is_installable(client):
    manifest = client.get("/manifest.webmanifest")
    assert manifest.mimetype == "application/manifest+json"
    data = manifest.get_json(force=True)
    assert data["start_url"] == "/admin" and data["display"] == "standalone"
    for icon in data["icons"]:
        assert client.get(icon["src"]).status_code == 200
    worker = client.get("/sw.js")
    assert worker.status_code == 200 and worker.mimetype == "text/javascript"
    page = client.get("/admin/login").get_data(as_text=True)
    assert 'rel="manifest"' in page and "serviceWorker" in page
    assert client.get("/favicon.ico").status_code == 200


def test_tool_page_offers_the_pc_reader_only_remotely(admin_client):
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    station = admin_client.get("/admin/input_tool").get_data(as_text=True)
    remote = admin_client.get(
        "/admin/input_tool", headers={"X-Forwarded-For": "100.64.0.2"}
    ).get_data(as_text=True)
    assert "localReader: false" in station
    assert "localReader: true" in remote
    assert "vx6336_serial.js" in remote


def test_nfc_test_page_needs_an_admin_session(client, admin_client):
    resp = client.get("/admin/nfc-test", headers={"Accept": "text/html"})
    assert resp.status_code == 302 and "/admin/login" in resp.headers["Location"]
    admin_client.post("/api/admin/login", json={"pin": TEST_PIN})
    html = admin_client.get("/admin/nfc-test").get_data(as_text=True)
    assert "Tes NFC HP" in html and "admin_nfc_test.js" in html


def test_login_pin_pad_only_on_station(client):
    station = client.get("/admin/login").get_data(as_text=True)
    assert 'id="pin-pad"' in station and 'inputmode="none"' in station
    remote = client.get(
        "/admin/login", environ_base={"REMOTE_ADDR": "10.42.0.1"}
    ).get_data(as_text=True)
    assert 'id="pin-pad"' not in remote and 'inputmode="numeric"' in remote


def test_old_kiosk_env_still_sets_the_station_session(monkeypatch):
    from config import _station_env

    monkeypatch.delenv("STATION_SESSION_SECONDS", raising=False)
    monkeypatch.setenv("KIOSK_SESSION_SECONDS", "45")
    assert _station_env("SESSION_SECONDS", "60") == "45"
    monkeypatch.setenv("STATION_SESSION_SECONDS", "90")
    assert _station_env("SESSION_SECONDS", "60") == "90"


def test_healthz_ok_and_503(client, monkeypatch):
    import app as app_module

    assert client.get("/healthz").get_json() == {"ok": True}

    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(app_module.db.session, "execute", boom)
    assert client.get("/healthz").status_code == 503


def test_pages_carry_frame_policy(client):
    csp = client.get("/station").headers["Content-Security-Policy"]
    assert "frame-ancestors 'self'" in csp
