"""Photobooth: slot detection on the real overlays, strip composition, storage
TTL, the capture loop with a fake clock, and the routes' access rules."""

from __future__ import annotations

import os
import re
import time

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")

import app as app_module  # noqa: E402
from tests.conftest import admin_session  # noqa: E402
from utils.photobooth import (  # noqa: E402
    BoothSettings,
    OverlayCache,
    Photobooth,
    PhotoboothStore,
    compose,
    list_layouts,
    plain_jpeg,
    slot_boxes,
    thumb_jpeg,
)

OVERLAYS = os.path.join(os.path.dirname(__file__), "..", "static", "photobooth", "overlays")


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FrameCamera:
    def __init__(self, frame=None):
        self.frame = frame

    def read(self):
        return None if self.frame is None else self.frame.copy()


def frame(color=(0, 0, 255)):
    f = np.zeros((480, 640, 3), dtype=np.uint8)
    f[:] = color
    return f


# ---------- layouts and slots ----------


def test_layouts_cover_every_overlay_file():
    layouts = list_layouts(OVERLAYS)
    assert len(layouts) == 36
    lay = layouts["midnight-gold_3-photos_band-bottom"]
    assert (lay.theme, lay.count, lay.band) == ("midnight-gold", 3, "bottom")
    assert lay.url == "/static/photobooth/overlays/midnight-gold/midnight-gold_3-photos_band-bottom.png"


@pytest.mark.parametrize("layout_id", sorted(list_layouts(OVERLAYS)))
def test_every_overlay_has_one_slot_per_photo(layout_id):
    lay = list_layouts(OVERLAYS)[layout_id]
    rgba, boxes = OverlayCache().get(lay.path)
    assert rgba.shape == (1920, 1080, 4)
    assert len(boxes) == lay.count
    order = [(b[1], b[0]) for b in boxes]
    assert order == sorted(order)
    for x, y, w, h in boxes:
        assert w > 300 and h > 200
        assert rgba[y + h // 2, x + w // 2, 3] == 0


def test_slot_boxes_ignores_thin_bands():
    alpha = np.full((300, 200), 255, dtype=np.uint8)
    alpha[10:20, 10:190] = 0  # 10 px: anti-aliasing, not a slot
    alpha[50:150, 20:180] = 0
    assert slot_boxes(alpha) == [(20, 50, 160, 100)]


# ---------- compose ----------


def test_compose_keeps_overlay_and_fills_slots():
    lay = list_layouts(OVERLAYS)["blueprint_2-photos_band-top"]
    rgba, boxes = OverlayCache().get(lay.path)
    jpeg = compose([frame(), frame()], rgba, boxes)
    out = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert out.shape == (1920, 1080, 3)
    x, y, w, h = boxes[0]
    assert out[y + h // 2, x + w // 2].tolist() == pytest.approx([0, 0, 255], abs=8)
    opaque = np.argwhere(rgba[:, :, 3] == 255)[0]
    assert out[opaque[0], opaque[1]].tolist() == pytest.approx(rgba[opaque[0], opaque[1], :3].tolist(), abs=8)


def test_compose_rejects_wrong_frame_count():
    lay = list_layouts(OVERLAYS)["blueprint_3-photos_band-top"]
    rgba, boxes = OverlayCache().get(lay.path)
    with pytest.raises(ValueError):
        compose([frame()], rgba, boxes)


# ---------- store ----------


def test_store_ttl_and_bad_tokens(tmp_path):
    now = [time.time()]
    store = PhotoboothStore(str(tmp_path), ttl_days=1, clock=lambda: now[0])
    token = store.save(b"jpeg")
    assert store.get(token)
    assert store.get("../../etc/passwd") is None
    assert store.get("short") is None
    now[0] += 2 * 86400
    assert store.get(token) is None
    store.purge()
    assert not os.listdir(str(tmp_path))


def test_store_keeps_a_set_together(tmp_path):
    now = [time.time()]
    store = PhotoboothStore(str(tmp_path), ttl_days=1, clock=lambda: now[0])
    token = store.save(b"strip", [b"one", b"two"])
    assert store.plain_count(token) == 2
    assert open(store.get(token, 2), "rb").read() == b"two"
    assert store.get(token, 100) is None and store.get(token, -1) is None
    other = store.save(b"strip", [b"one"])
    assert store.delete(token)
    assert sorted(os.listdir(str(tmp_path))) == sorted([other + ".jpg", other + ".1.jpg"])
    now[0] += 2 * 86400
    store.purge()
    assert not os.listdir(str(tmp_path))


def test_store_drops_oldest_when_full(tmp_path):
    store = PhotoboothStore(str(tmp_path), max_bytes=10)
    first = store.save(b"123456")
    os.utime(store.get(first), (1, time.time() - 60))
    second = store.save(b"123456")
    assert store.get(first) is None
    assert store.get(second)


def _size(jpeg):
    img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    return img.shape[1], img.shape[0]


def test_plain_downscales_to_long_side_and_never_upscales():
    big = np.zeros((2160, 3840, 3), dtype=np.uint8)
    assert _size(plain_jpeg(big)) == (2560, 1440)
    assert _size(plain_jpeg(frame())) == (640, 480)
    assert _size(thumb_jpeg(big)) == (480, 270)


def test_purge_warns_when_storage_forces_sets_out(tmp_path, caplog):
    store = PhotoboothStore(str(tmp_path), max_bytes=10)
    first = store.save(b"123456")
    os.utime(store.get(first), (1, time.time() - 60))
    with caplog.at_level("WARNING", logger="utils.photobooth"):
        store.save(b"123456")
    assert "removed 1 set" in caplog.text


def test_thumbs_stay_with_their_set(tmp_path):
    store = PhotoboothStore(str(tmp_path), max_bytes=40)
    old = store.save(b"strip", [b"p1", b"p2"], [b"t1", b"t2"])
    assert store.plain_count(old) == 2  # thumbs are not counted as plains
    assert open(store.get(old, 51), "rb").read() == b"t1"
    for n in (0, 1, 2, 51, 52):
        os.utime(store.get(old, n), (1, time.time() - 60))
    store.save(b"x" * 30, [b"y"], [b"z"])  # over budget: the whole old set goes
    assert [n for n in os.listdir(str(tmp_path)) if n.startswith(old)] == []
    roomy = PhotoboothStore(str(tmp_path))
    keep = roomy.save(b"strip", [b"p1"], [b"t1"])
    assert roomy.delete(keep)
    assert not [n for n in os.listdir(str(tmp_path)) if n.startswith(keep)]


# ---------- capture loop ----------


def make_booth(tmp_path, camera, press=True, **kw):
    """A booth on a fake clock; with press=True a visitor presses the button
    whenever the capture waits for the next shot."""
    clock = FakeClock()
    beeps = []
    target = []

    def sleep(s):
        clock.sleep(s)
        running = target[0]._running if target else None
        if press and running is not None and running.phase == "waiting":
            running.trigger.set()

    booth = Photobooth(
        camera,
        PhotoboothStore(str(tmp_path)),
        list_layouts(OVERLAYS),
        beep=lambda **p: beeps.append(p),
        settings=BoothSettings(),
        clock=clock,
        sleep=sleep,
        threaded=False,
        **kw,
    )
    target.append(booth)
    booth.press_target = target
    return booth, beeps


def test_capture_takes_every_shot_and_saves_strip(tmp_path):
    booth, beeps = make_booth(tmp_path, FrameCamera(frame()))
    c = booth.start("orbit-teal_4-photos_band-middle", shoot=True)
    assert c.state == "ready", c.error
    assert c.shot == 4 and c.flash_seq == 4
    assert booth.store.get(c.photo_token)
    assert len(beeps) == 4 * 3 + 4  # 3-2-1 per shot, plus the shutter
    # the plain shots are kept too: whole camera frame, no overlay
    assert booth.store.plain_count(c.photo_token) == 4
    plain = cv2.imread(booth.store.get(c.photo_token, 1))
    assert plain.shape == (480, 640, 3)
    assert booth.store.get(c.photo_token, 5) is None


class SizingCamera:
    """Like OpenCVCamera: request_size() switches between a small and a big
    frame; read_stamped() stamps with time.monotonic()."""

    def __init__(self):
        self.size = None
        self.requests = []

    def request_size(self, size):
        self.requests.append(size)
        self.size = size

    def size_pending(self):
        return False

    def _frame(self):
        w, h = self.size or (640, 480)
        f = np.zeros((h, w, 3), dtype=np.uint8)
        f[:, : w // 2] = (0, 0, 255)  # left half red, right half blue
        f[:, w // 2 :] = (255, 0, 0)
        return f

    def read(self):
        return self._frame()

    def read_stamped(self):
        return self._frame(), time.monotonic() + 1


def test_shots_use_the_big_size_and_plain_is_not_mirrored(tmp_path):
    cam = SizingCamera()
    booth, _ = make_booth(tmp_path, cam)
    booth.settings.still_size = (1920, 1080)
    c = booth.start("orbit-teal_2-photos_band-top", shoot=True)
    assert c.state == "ready", c.error
    # big size for each countdown, back to normal after each shot (and at the end)
    assert cam.requests[:4] == [(1920, 1080), None, (1920, 1080), None]
    assert cam.size is None
    plain = cv2.imread(booth.store.get(c.photo_token, 1))
    assert plain.shape == (1080, 1920, 3)
    assert plain[540, 100].tolist() == pytest.approx([0, 0, 255], abs=10)  # left stays left
    strip = cv2.imread(booth.store.get(c.photo_token))
    x, y, w, h = booth.layout_slots("orbit-teal_2-photos_band-top")[0]
    assert strip[y + h // 2, x + 20].tolist() == pytest.approx([255, 0, 0], abs=10)  # strip is mirrored


def test_no_size_switch_when_disabled(tmp_path):
    cam = SizingCamera()
    booth, _ = make_booth(tmp_path, cam)
    booth.settings.still_size = None
    c = booth.start("orbit-teal_2-photos_band-top", shoot=True)
    assert c.state == "ready"
    assert cam.requests == []


def test_each_shot_waits_for_a_press(tmp_path):
    booth, beeps = make_booth(tmp_path, FrameCamera(frame()), press=False)
    c = booth.start("orbit-teal_2-photos_band-top")
    # nobody pressed: no countdown ran, the capture gave up
    assert c.state == "failed" and "Waktu habis" in c.error
    assert c.shot == 0 and beeps == []


def test_shoot_only_while_waiting(tmp_path):
    from utils.photobooth import PhotoboothError

    booth, _ = make_booth(tmp_path, FrameCamera(frame()))
    with pytest.raises(PhotoboothError):
        booth.shoot("no-such-token")
    c = booth.start("orbit-teal_2-photos_band-top", shoot=True)
    with pytest.raises(PhotoboothError):  # finished
        booth.shoot(c.token)


def test_capture_fails_without_camera_frames(tmp_path):
    booth, _ = make_booth(tmp_path, FrameCamera(None))
    c = booth.start("orbit-teal_2-photos_band-top", shoot=True)
    assert c.state == "failed"
    assert "Kamera" in c.error


def test_unknown_layout_and_unavailable(tmp_path):
    from utils.photobooth import PhotoboothError

    booth, _ = make_booth(tmp_path, FrameCamera(frame()))
    with pytest.raises(PhotoboothError):
        booth.start("../secret")
    off, _ = make_booth(tmp_path, FrameCamera(frame()), unavailable="Kamera tidak aktif.")
    with pytest.raises(PhotoboothError):
        off.start("orbit-teal_2-photos_band-top")


# ---------- routes ----------


@pytest.fixture()
def booth(tmp_path, monkeypatch):
    b, _ = make_booth(tmp_path, FrameCamera(frame()))
    monkeypatch.setattr(app_module.photobooth, "store", b.store)
    monkeypatch.setattr(app_module.photobooth, "camera", b.camera)
    monkeypatch.setattr(app_module.photobooth, "unavailable", None)
    monkeypatch.setattr(app_module.photobooth, "_threaded", False)
    monkeypatch.setattr(app_module.photobooth, "_clock", b._clock)
    monkeypatch.setattr(app_module.photobooth, "_sleep", b._sleep)
    b.press_target[0] = app_module.photobooth  # the visitor presses on the app's booth
    return app_module.photobooth


def test_admin_pages_need_login(client):
    assert client.get("/admin/photobooth").status_code in (302, 401)
    assert client.get("/api/admin/photobooth/layouts").status_code in (302, 401)
    res = client.post("/api/photobooth/start", json={"layout": "orbit-teal_2-photos_band-top"})
    assert res.status_code == 401


def test_booth_flow_and_public_download(client, booth):
    admin_session(client)
    assert client.get("/admin/photobooth").status_code == 200
    layouts = client.get("/api/admin/photobooth/layouts").get_json()["layouts"]
    assert len(layouts) == 36
    page = client.get("/admin/photobooth/booth?layout=orbit-teal_2-photos_band-top")
    assert page.status_code == 200

    # The booth pass keeps the booth working after the admin session ends.
    with client.session_transaction() as sess:
        sess.pop("admin_logged_in")
    slots = client.get("/api/photobooth/slots/orbit-teal_2-photos_band-top").get_json()
    assert len(slots["slots"]) == 2
    assert client.post("/api/photobooth/start", json={"layout": "nope"}).status_code == 400
    started = client.post(
        "/api/photobooth/start", json={"layout": "orbit-teal_2-photos_band-top", "shoot": True}
    ).get_json()
    status = client.get("/api/photobooth/status/" + started["token"]).get_json()
    assert status["state"] == "ready"
    token = status["photo_token"]
    assert status["download_url"].endswith("/pb/" + token)
    assert client.post("/api/photobooth/shoot/" + started["token"]).status_code == 409
    assert client.get("/api/photobooth/photo/{}/preview".format(token)).status_code == 200
    # admin-only pages stay closed with just the booth pass
    assert client.get("/admin/photobooth").status_code in (302, 401)

    # the visitor's phone: no session at all
    phone = app_module.app.test_client()
    page = phone.get("/pb/" + token)
    assert page.status_code == 200
    # The foto host serves only /pb/*: the page may not load anything else.
    refs = re.findall(r'(?:src|href)="([^"]+)"', page.get_data(as_text=True))
    assert refs and all(r.startswith("/pb/") or r.startswith("data:") for r in refs), refs
    # strip plus both plain shots, each downloadable
    for n in (1, 2):
        assert "/pb/{}/foto-{}.jpg?dl=1".format(token, n) in refs
        plain = phone.get("/pb/{}/foto-{}.jpg?dl=1".format(token, n))
        assert plain.status_code == 200 and "polos-{}".format(n) in plain.headers["Content-Disposition"]
    assert phone.get("/pb/{}/foto-3.jpg".format(token)).status_code == 404
    for n in (1, 2):
        assert "/pb/{}/thumb-{}.jpg".format(token, n) in refs
        assert phone.get("/pb/{}/thumb-{}.jpg".format(token, n)).status_code == 200
    assert phone.get("/pb/{}/thumb-3.jpg".format(token)).status_code == 404
    # a set saved without thumbnails serves the full plain
    old = booth.store.save(b"strip", [b"plain"])
    assert phone.get("/pb/{}/thumb-1.jpg".format(old)).data == b"plain"
    img = phone.get("/pb/{}/foto.jpg?dl=1".format(token))
    assert img.status_code == 200 and img.mimetype == "image/jpeg"
    assert "attachment" in img.headers["Content-Disposition"]
    assert phone.get("/pb/AAAAAAAAAAAAAAAAAAAAAA").status_code == 404
    assert phone.get("/api/photobooth/photo/{}/preview".format(token)).status_code == 401

    # Ulangi deletes the strip; exit drops the pass
    assert client.post("/api/photobooth/photo/{}/delete".format(token)).status_code == 200
    assert phone.get("/pb/" + token).status_code == 404
    assert phone.get("/pb/{}/foto-1.jpg".format(token)).status_code == 404
    client.post("/api/photobooth/exit")
    assert client.get("/api/photobooth/slots/orbit-teal_2-photos_band-top").status_code == 401


def test_booth_page_rejects_unknown_layout(client):
    admin_session(client)
    res = client.get("/admin/photobooth/booth?layout=../../x")
    assert res.status_code == 302


# ---------- public foto host (no Cloudflare Access) ----------

FOTO = "https://foto.labfabrikasi-itb.my.id"


def test_public_hostname_only_when_it_differs_from_admin():
    from routes.photobooth_routes import public_hostname

    admin = "https://admin.labfabrikasi-itb.my.id"
    assert public_hostname(FOTO, admin) == "foto.labfabrikasi-itb.my.id"
    assert public_hostname(admin, admin) is None
    assert public_hostname("", admin) is None


def test_qr_points_at_the_foto_host(client, booth):
    admin_session(client)
    started = client.post("/api/photobooth/start", json={"layout": "orbit-teal_2-photos_band-top"}).get_json()
    status = client.get("/api/photobooth/status/" + started["token"]).get_json()
    assert status["download_url"] == FOTO + "/pb/" + status["photo_token"]
    qr = client.get("/api/photobooth/photo/{}/qr".format(status["photo_token"])).get_json()
    assert qr["url"] == status["download_url"]


@pytest.mark.parametrize(
    "path",
    ["/", "/admin", "/admin/photobooth", "/admin/login", "/station", "/api/photobooth/start",
     "/camera/stream", "/static/css/ui.css", "/manifest.webmanifest", "/p/abc", "/pb", "/PB/x"],
)
def test_foto_host_serves_nothing_but_pb(client, path):
    admin_session(client)  # even with an admin cookie
    assert client.get(path, base_url=FOTO).status_code == 404
    assert client.post(path, base_url=FOTO).status_code == 404


def test_foto_host_serves_the_download(client, booth):
    token = booth.store.save(b"\xff\xd8jpeg")
    page = client.get("/pb/" + token, base_url=FOTO)
    assert page.status_code == 200
    img = client.get("/pb/{}/foto.jpg".format(token), base_url=FOTO + ":443")
    assert img.status_code == 200
    assert client.get("/pb/AAAAAAAAAAAAAAAAAAAAAA", base_url=FOTO).status_code == 404
    # the admin host is untouched
    assert client.get("/admin/login").status_code == 200


# ---------- OpenCVCamera size switch (fake capture device) ----------


class FakeCap:
    """Clamps asked sizes to its largest mode, like a V4L2 driver."""

    MAX = (2592, 1944)

    def __init__(self):
        self.props = {cv2.CAP_PROP_FRAME_WIDTH: 640, cv2.CAP_PROP_FRAME_HEIGHT: 480}
        self.grabs = 0

    def set(self, prop, value):
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            value = min(value, self.MAX[0])
        if prop == cv2.CAP_PROP_FRAME_HEIGHT:
            value = min(value, self.MAX[1])
        self.props[prop] = value
        return True

    def get(self, prop):
        return self.props.get(prop, 0)

    def grab(self):
        self.grabs += 1
        return True


def test_opencv_camera_switches_size_and_back():
    from utils.camera import OpenCVCamera

    cam = OpenCVCamera(0, 640, 480)
    cap = FakeCap()
    assert not cam.size_pending()
    cam.request_size((3840, 2160))
    assert cam.size_pending()
    cam._apply_size(cap)
    assert not cam.size_pending()
    assert cam.frame_size() == (2592, 1944)  # the camera's largest
    assert cap.props[cv2.CAP_PROP_FOURCC] == cv2.VideoWriter_fourcc(*"MJPG")
    cam.request_size(None)
    cam._apply_size(cap)
    assert cam.frame_size() == (640, 480)


def test_stream_jpeg_is_scaled_down_for_big_frames():
    from utils.camera import STREAM_MAX_WIDTH, OpenCVCamera

    cam = OpenCVCamera(0, 640, 480)
    cam._frame = np.zeros((1944, 2592, 3), dtype=np.uint8)
    cam._frame_time = time.monotonic()
    img = cv2.imdecode(np.frombuffer(cam.jpeg(), np.uint8), cv2.IMREAD_COLOR)
    assert img.shape[1] == STREAM_MAX_WIDTH


def test_station_quick_entry_only_from_the_station(client, booth):
    # the station's own browser (loopback, no proxy header): straight into the booth
    page = client.get("/photobooth?layout=orbit-teal_3-photos_band-top")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert 'data-layout="orbit-teal_3-photos_band-top"' in body and 'data-exit="/"' in body
    assert client.get("/api/photobooth/slots/orbit-teal_3-photos_band-top").status_code == 200
    # no or unknown layout: the picker, with the layouts embedded and opening /photobooth
    for url in ("/photobooth", "/photobooth?layout=../x"):
        pick = client.get(url).get_data(as_text=True)
        assert 'id="pb-layouts"' in pick and 'data-href="/photobooth"' in pick
        assert "orbit-teal_2-photos_band-top" in pick and 'id="booth"' not in pick
    # a remote client (proxied) gets nothing and no booth pass
    remote = app_module.app.test_client()
    assert remote.get("/photobooth", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 404
    assert remote.get("/api/photobooth/slots/orbit-teal_3-photos_band-top").status_code == 401
    remote2 = app_module.app.test_client()
    assert remote2.get("/photobooth", environ_base={"REMOTE_ADDR": "10.0.0.5"}).status_code == 404


def test_store_ttl_zero_never_expires(tmp_path):
    now = [time.time()]
    store = PhotoboothStore(str(tmp_path), ttl_days=0, clock=lambda: now[0])
    token = store.save(b"jpeg")
    now[0] += 400 * 86400
    assert store.get(token)
    store.purge()
    assert store.get(token)
