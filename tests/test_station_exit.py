"""Exit to the desktop: Admin asks the app, station.sh on the host closes the
browser (audit 2026-12-29: R-11, S-03), and the installer's PIN step (R-12)."""

import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

import pytest

import app as app_module
import routes.station_routes as station_routes
from tests.conftest import admin_session

ROOT = Path(__file__).resolve().parents[1]
URL = "/api/station/exit-desktop"
REQUEST = "exit-desktop.request"  # agreed between the app and station.sh


@pytest.fixture()
def instance(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module.app, "instance_path", str(tmp_path))
    monkeypatch.setattr(station_routes, "EXIT_WAIT_SECONDS", 0.5)
    return tmp_path


def _is_admin(client):
    with client.session_transaction() as session:
        return bool(session.get("admin_logged_in"))


def test_exit_needs_an_admin_session_on_the_station(client, instance):
    assert client.post(URL, json={}).status_code == 401
    admin_session(client)
    remote = client.post(URL, json={}, environ_base={"REMOTE_ADDR": "10.42.0.1"})
    proxied = client.post(URL, json={}, headers={"X-Forwarded-For": "1.2.3.4"})
    assert remote.status_code == proxied.status_code == 403
    assert _is_admin(client) and list(instance.iterdir()) == []


def test_exit_needs_the_csrf_token(client, instance, monkeypatch):
    admin_session(client)
    monkeypatch.setitem(app_module.app.config, "WTF_CSRF_ENABLED", True)
    assert client.post(URL, json={}).status_code == 400
    assert list(instance.iterdir()) == []


def test_exit_without_a_watcher_is_not_a_success(client, instance):
    admin_session(client)
    res = client.post(URL, json={})
    assert res.status_code == 503 and res.get_json()["success"] is False
    assert list(instance.iterdir()) == []  # nothing left to close a later browser
    assert _is_admin(client)


def test_exit_taken_by_the_watcher_ends_the_admin_session(client, instance):
    admin_session(client)

    def watch():
        request = instance / REQUEST
        for _ in range(100):
            if request.exists():
                request.unlink()
                return
            time.sleep(0.01)

    watcher = threading.Thread(target=watch)
    watcher.start()
    res = client.post(URL, json={})
    watcher.join()
    assert res.status_code == 200 and res.get_json()["success"] is True
    assert not _is_admin(client)


def test_exit_button_is_in_the_admin_menu_of_the_station_only(client):
    admin_session(client)
    page = client.get("/admin").get_data(as_text=True)
    assert 'id="exit-desktop"' in page and 'id="exit-dialog"' in page
    remote = client.get("/admin", environ_base={"REMOTE_ADDR": "10.42.0.1"})
    assert "exit-desktop" not in remote.get_data(as_text=True)
    assert "exit-desktop" not in client.get("/station").get_data(as_text=True)
    assert client.get("/admin/login?keluar=1").status_code == 302


# ---- deploy/jetson/station.sh with a stand-in browser ----


def _script(path, body):
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)


@pytest.fixture(params=["chromium", "firefox"])
def station_sh(request, tmp_path):
    """station.sh with only stand-ins on PATH: no real browser, X or curl."""
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("dirname", "grep", "rm", "seq", "sleep"):
        (tools / name).symlink_to(shutil.which(name))
    _script(tools / "curl", "exit 0")
    _script(tools / "xset", "exit 0")
    _script(tools / request.param, 'echo up > "%s"\nexec sleep 60' % (tmp_path / "up"))
    instance = tmp_path / "instance"
    instance.mkdir()
    wanted = instance / REQUEST
    wanted.touch()  # left over from before the boot
    process = subprocess.Popen(
        [shutil.which("bash"), str(ROOT / "deploy/jetson/station.sh")],
        env={"PATH": str(tools), "TPT_RFID_INSTANCE": str(instance)},
        start_new_session=True,
    )
    for _ in range(100):
        if (tmp_path / "up").exists():
            break
        time.sleep(0.05)
    yield process, wanted
    os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def test_station_sh_closes_the_browser_on_a_new_request_only(station_sh):
    process, wanted = station_sh
    assert not wanted.exists()
    time.sleep(1.5)
    assert process.poll() is None  # the old request closed nothing
    wanted.touch()
    process.wait(6)
    assert not wanted.exists()


# ---- deploy/jetson/install.sh: "is there a PIN" ----


@pytest.mark.skipif(os.geteuid() == 0, reason="install.sh refuses root")
@pytest.mark.parametrize(
    "line, is_set",
    [
        ("", False),
        ("ADMIN_PIN_HASH=\n", False),
        ("ADMIN_PIN_HASH=''\n", False),
        ('ADMIN_PIN_HASH=""\n', False),
        ("ADMIN_PIN_HASH='scrypt:32768:8:1$x$y'\n", True),
        ("ADMIN_PIN_HASH=scrypt:32768:8:1$x$y\n", True),
    ],
)
def test_installer_asks_for_a_pin_unless_one_is_set(tmp_path, line, is_set):
    app_dir = tmp_path / "app"
    shutil.copytree(ROOT / "deploy/jetson", app_dir / "deploy/jetson")
    (app_dir / ".env").write_text("FLASK_ENV=production\n" + line)

    def install(bind):
        return subprocess.run(
            ["bash", str(app_dir / "deploy/jetson/install.sh")],
            env={**os.environ, "DRY_RUN": "1", "HOME": str(tmp_path), "TPT_RFID_BIND": bind},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )

    local = install("127.0.0.1:5000")
    assert local.returncode == 0
    assert ("scripts/set_admin_pin.py %s/.env" % app_dir in local.stdout) is not is_set
    assert "scrypt" not in local.stdout
    assert (install("0.0.0.0:5000").returncode == 0) is is_set
