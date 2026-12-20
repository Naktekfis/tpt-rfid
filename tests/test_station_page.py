from pathlib import Path

from tests.conftest import EXTERNAL_ASSET

STATIC = Path(__file__).resolve().parent.parent / "static"


def test_station_page_renders_without_external_assets(client):
    resp = client.get("/station")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'name="csrf-token"' in html
    assert not EXTERNAL_ASSET.search(html)
    assert "tailwind" not in html.lower()


def test_station_guidebook_links_to_configured_public_index(client, app, monkeypatch):
    url = "https://guides.example.test/index.html"
    monkeypatch.setitem(app.config, "GUIDEBOOK_URL", url)
    html = client.get("/station").get_data(as_text=True)
    assert 'id="guidebook-open"' in html
    assert f'<a href="{url}"' in html
    assert f'alt="QR buku panduan Orbit" width="410" height="410" title="{url}"' in html


def test_station_static_assets_are_local():
    for rel in (
        "css/tokens.css",
        "css/ui.css",
        "css/station.css",
        "js/ui.js",
        "js/station.js",
    ):
        text = (STATIC / rel).read_text(encoding="utf-8")
        assert not EXTERNAL_ASSET.search(text), rel
        assert "http://" not in text and "https://" not in text, rel
    for weight in ("Regular", "SemiBold", "Bold"):
        assert (STATIC / "fonts" / f"Poppins-{weight}.woff2").stat().st_size > 5000


def test_tool_type_photo_and_board_url(client, database):
    from utils import db
    from utils.models import ToolType

    tt = database.create_tool_type("Bor Listrik")
    database.create_tool(
        {
            "name": "Bor Listrik #1",
            "rfid_uid": "EPC-1",
            "type_id": int(tt["type_id"]),
            "unit_no": 1,
        }
    )
    url = f"/api/tool_type/{tt['type_id']}/photo"
    assert client.get(url).status_code == 404
    assert client.get("/api/station/state").get_json()["board"][0]["photo_url"] == ""

    row = db.session.get(ToolType, int(tt["type_id"]))
    row.photo_data = b"\x89PNG fake"
    row.photo_mimetype = "image/png"
    db.session.commit()

    resp = client.get(url)
    assert resp.status_code == 200
    assert resp.mimetype == "image/png"
    assert resp.data == b"\x89PNG fake"
    assert client.get("/api/station/state").get_json()["board"][0]["photo_url"] == url
    assert client.get("/api/tool_type/9999/photo").status_code == 404


def test_devices_status(client):
    data = client.get("/api/devices/status").get_json()
    assert data["success"] is True
    assert data["reader"]["mode"] == "mock"
    assert data["camera"]["enabled"] is False


def test_station_state_gives_alarm_age_and_overlay_timeout(client, database, tool):
    from datetime import datetime, timedelta

    from utils.models import AlarmEvent, db

    alarm = database.create_alarm(int(tool["tool_id"]))
    row = db.session.get(AlarmEvent, int(alarm["alarm_id"]))
    row.started_at = datetime.utcnow() - timedelta(seconds=45)
    db.session.commit()

    data = client.get("/api/station/state").get_json()
    assert data["alarm_overlay_seconds"] == 30
    [shown] = data["alarms"]
    assert shown["alarm_id"] == alarm["alarm_id"]
    assert 44 <= shown["age_seconds"] < 60
    # The overlay timeout only hides it on the station; the alarm stays open.
    assert database.open_alarm_for_tool(int(tool["tool_id"])) is not None


def test_station_page_has_no_alarm_overlay_keypad_or_return_ui_but_a_notice(client):
    html = client.get("/station").get_data(as_text=True)
    for gone in ("alarm-close-btn", 'id="alarm"', "Matikan alarm", "qr-nim", "qr-pad", "Dikembalikan"):
        assert gone not in html
    assert 'id="notice-izin"' in html and "Alat diambil tanpa izin" in html
    assert 'id="qr-open"' in html and 'id="guide-open"' in html
    assert "\u2014" not in html
    # White variants on the dark brand bar (static/assets/*_white.png).
    assert "assets/Logo_Teknik_Fisika_white.png" in html
    assert "assets/Logo_ITB_white.png" in html


def test_station_has_a_plain_admin_link(client):
    html = client.get("/station").get_data(as_text=True)
    assert 'class="rack__admin" href="/admin/login">' in html
