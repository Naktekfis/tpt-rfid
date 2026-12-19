"""Photobooth (Lainnya ▸ Photobooth): admin setup page, the full-screen booth
on the station, and the public download page a visitor reaches from the QR.

Opening the booth (an admin page) grants this browser session a booth pass
for PHOTOBOOTH_SESSION_HOURS, so an event outlives a 15-minute face-login
session; the pass only allows the booth's own capture endpoints. /pb/<token>
is public: read-only, a 128-bit token, rate-limited, gone after the TTL.

The admin host sits behind Cloudflare Access, so the QR points at a second
tunnel hostname without Access (PHOTOBOOTH_BASE_URL, foto.…). Requests for
that host get /pb/* and nothing else: every other path is a 404 there.
"""

from __future__ import annotations

import base64
import functools
import time
from urllib.parse import urlsplit

from flask import Blueprint, jsonify, redirect, render_template, request, send_file, session, url_for

from utils.helpers import is_station_request
from utils.photobooth import THUMB_OFFSET, PhotoboothError

BOOTH_KEY = "photobooth_until"


def public_hostname(photobooth_url, admin_url):
    """Host of PHOTOBOOTH_BASE_URL when it differs from the admin host, else None
    (then nothing is locked: QR links go to the admin host)."""
    host = (urlsplit(photobooth_url or "").hostname or "").lower()
    admin = (urlsplit(admin_url or "").hostname or "").lower()
    return host if host and host != admin else None


def create_photobooth_blueprint(booth, admin_required, limiter, config, qr_png, ip_key=None):
    bp = Blueprint("photobooth", __name__)
    base_url = (config.get("PHOTOBOOTH_BASE_URL") or config.get("PHONE_BASE_URL") or "").rstrip("/")
    public_host = public_hostname(config.get("PHOTOBOOTH_BASE_URL"), config.get("PHONE_BASE_URL"))
    pass_seconds = float(config.get("PHOTOBOOTH_SESSION_HOURS", 12)) * 3600
    ttl_days = float(config.get("PHOTOBOOTH_TTL_DAYS", 0))
    public_limit = limiter.limit("300 per minute", key_func=ip_key) if ip_key else limiter.limit("300 per minute")

    def booth_required(f):
        @functools.wraps(f)
        def wrapped(*args, **kwargs):
            if session.get("admin_logged_in") or session.get(BOOTH_KEY, 0) > time.time():
                return f(*args, **kwargs)
            return jsonify(success=False, error="Mode photobooth berakhir. Buka lagi dari menu admin."), 401

        return wrapped

    @bp.before_app_request
    def lock_public_host():
        # The download host has no Cloudflare Access: only the visitor pages.
        if public_host and request.host.split(":")[0].lower() == public_host:
            if not request.path.startswith("/pb/"):
                return "Not Found", 404, {"Content-Type": "text/plain; charset=utf-8"}
        return None

    def _layouts():
        return sorted(
            (lay.to_dict() for lay in booth.layouts.values()),
            key=lambda d: (d["theme"], d["count"], ["top", "middle", "bottom"].index(d["band"])),
        )

    def _download_url(photo_token):
        root = base_url or request.url_root.rstrip("/")
        return root + url_for("photobooth.download_page", token=photo_token)

    # ---- admin ----

    @bp.route("/admin/photobooth")
    @admin_required
    def page():
        return render_template("admin_photobooth.html", available=booth.available, reason=booth.unavailable)

    @bp.route("/admin/photobooth/booth")
    @admin_required
    def booth_page():
        layout_id = request.args.get("layout", "")
        if layout_id not in booth.layouts:
            return redirect(url_for("photobooth.page"))
        session[BOOTH_KEY] = time.time() + pass_seconds
        return render_template(
            "photobooth_booth.html",
            layout=booth.layouts[layout_id].to_dict(),
            ttl_days=int(ttl_days),
            exit_url=url_for("photobooth.page"),
        )

    @bp.route("/photobooth")
    def station_booth():
        # Hidden quick entry: 5 taps on the station's reader tab (station.js).
        # No admin login, so only the station's own browser may open it.
        if not is_station_request(request):
            return "Not Found", 404, {"Content-Type": "text/plain; charset=utf-8"}
        layout_id = request.args.get("layout", "")
        if layout_id not in booth.layouts or not booth.available:
            # the picker first; it opens /photobooth?layout=<id>
            return render_template(
                "photobooth_pick.html",
                available=booth.available,
                reason=booth.unavailable,
                pick={"success": True, "available": booth.available, "layouts": _layouts()},
            )
        session[BOOTH_KEY] = time.time() + pass_seconds
        return render_template(
            "photobooth_booth.html",
            layout=booth.layouts[layout_id].to_dict(),
            ttl_days=int(ttl_days),
            exit_url="/",
        )

    @bp.route("/api/admin/photobooth/layouts")
    @admin_required
    def layouts():
        return jsonify(success=True, available=booth.available, reason=booth.unavailable, layouts=_layouts())

    # ---- booth (admin or booth pass) ----

    @bp.route("/api/photobooth/slots/<layout_id>")
    @booth_required
    def slots(layout_id):
        if layout_id not in booth.layouts:
            return jsonify(success=False, error="Layout tidak dikenal."), 400
        boxes = booth.layout_slots(layout_id)
        return jsonify(success=True, width=1080, height=1920, slots=[list(b) for b in boxes])

    @bp.route("/api/photobooth/start", methods=["POST"])
    @limiter.limit("20 per minute")
    @booth_required
    def start():
        data = request.get_json(silent=True) or {}
        layout_id = str(data.get("layout", ""))
        if layout_id not in booth.layouts:
            return jsonify(success=False, error="Layout tidak dikenal."), 400
        try:
            c = booth.start(layout_id, shoot=bool(data.get("shoot")))
        except PhotoboothError as exc:
            return jsonify(success=False, error=str(exc)), 503
        return jsonify(success=True, **c.to_dict())

    @bp.route("/api/photobooth/shoot/<token>", methods=["POST"])
    @limiter.limit("60 per minute")
    @booth_required
    def shoot(token):
        try:
            c = booth.shoot(token)
        except PhotoboothError as exc:
            return jsonify(success=False, error=str(exc)), 409
        return jsonify(success=True, **c.to_dict())

    @bp.route("/api/photobooth/status/<token>")
    @booth_required
    def status(token):
        c = booth.get(token)
        if c is None:
            return jsonify(success=False, error="Sesi foto tidak ditemukan."), 404
        body = c.to_dict()
        if c.photo_token:
            body["preview_url"] = url_for("photobooth.preview", token=c.photo_token)
            body["download_url"] = _download_url(c.photo_token)
        return jsonify(success=True, **body)

    @bp.route("/api/photobooth/cancel/<token>", methods=["POST"])
    @booth_required
    def cancel(token):
        booth.cancel(token)
        return jsonify(success=True)

    @bp.route("/api/photobooth/photo/<token>/qr")
    @booth_required
    def qr(token):
        if booth.store.get(token) is None:
            return jsonify(success=False, error="Foto tidak ditemukan."), 404
        url = _download_url(token)
        png = qr_png(url)
        return jsonify(success=True, url=url, qr="data:image/png;base64," + base64.b64encode(png).decode("ascii"))

    @bp.route("/api/photobooth/photo/<token>/preview")
    @booth_required
    def preview(token):
        path = booth.store.get(token)
        if path is None:
            return jsonify(success=False, error="Foto tidak ditemukan."), 404
        resp = send_file(path, mimetype="image/jpeg", max_age=0)
        resp.headers["Cache-Control"] = "no-store, private"
        return resp

    @bp.route("/api/photobooth/photo/<token>/delete", methods=["POST"])
    @booth_required
    def delete(token):
        booth.store.delete(token)
        return jsonify(success=True)

    @bp.route("/api/photobooth/exit", methods=["POST"])
    def exit_booth():
        session.pop(BOOTH_KEY, None)
        return jsonify(success=True)

    # ---- public (visitor's phone) ----

    @bp.route("/pb/<token>")
    @public_limit
    def download_page(token):
        if booth.store.get(token) is None:
            return render_template("photobooth_download.html", token=None), 404
        return render_template(
            "photobooth_download.html",
            token=token,
            plains=range(1, booth.store.plain_count(token) + 1),
            ttl_days=int(ttl_days),
        )

    @bp.route("/pb/<token>/thumb-<int:index>.jpg")
    @public_limit
    def thumb_file(token, index):
        # small copy of plain shot `index` (1..49); sets saved before thumbnails fall back to the full file
        path = None
        if 1 <= index < THUMB_OFFSET:
            path = booth.store.get(token, THUMB_OFFSET + index) or booth.store.get(token, index)
        if path is None:
            return "Foto tidak ditemukan", 404, {"Content-Type": "text/plain; charset=utf-8"}
        resp = send_file(path, mimetype="image/jpeg", max_age=0)
        resp.headers["Cache-Control"] = "private, max-age=3600"
        resp.headers["X-Robots-Tag"] = "noindex"
        return resp

    @bp.route("/pb/<token>/foto.jpg", defaults={"index": 0})
    @bp.route("/pb/<token>/foto-<int:index>.jpg")
    @public_limit
    def download_file(token, index):
        # index 0 = the strip with the layout; 1..N = plain shots, no layout
        path = booth.store.get(token, index) if index >= 0 else None
        if path is None:  # plain 404: the app's 404 handler would redirect to the station
            return "Foto tidak ditemukan", 404, {"Content-Type": "text/plain; charset=utf-8"}
        attach = request.args.get("dl") == "1"
        name = "photobooth-teknik-fisika-itb{}.jpg".format("-polos-{}".format(index) if index else "")
        resp = send_file(
            path,
            mimetype="image/jpeg",
            as_attachment=attach,
            download_name=name,
            max_age=0,
        )
        resp.headers["Cache-Control"] = "private, max-age=3600"
        resp.headers["X-Robots-Tag"] = "noindex"
        return resp

    return bp
