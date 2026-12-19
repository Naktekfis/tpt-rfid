"""Camera stream shared by tool photography; no face dependencies."""

from __future__ import annotations

import threading
import time

from flask import Blueprint, Response, jsonify, request, session

from routes.photobooth_routes import BOOTH_KEY
from utils.helpers import is_station_request

MAX_STREAMS = 2


def create_camera_blueprint(camera):
    bp = Blueprint("camera", __name__)
    lock = threading.Lock()
    active = [0]

    @bp.route("/camera/stream", methods=["GET"])
    def camera_stream():
        if not (
            is_station_request(request)
            or session.get("admin_logged_in")
            or session.get(BOOTH_KEY, 0) > time.time()
        ):
            return jsonify({"success": False, "error": "Akses ditolak"}), 403
        if not camera.status().get("enabled"):
            return jsonify({"success": False, "error": "Kamera tidak aktif"}), 503

        with lock:
            if active[0] >= MAX_STREAMS:
                return jsonify({"success": False, "error": "Terlalu banyak penonton kamera"}), 503
            active[0] += 1

        def frames():
            try:
                while True:
                    jpeg = camera.jpeg()
                    if jpeg is None:
                        time.sleep(0.2)
                        continue
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n")
                    time.sleep(0.1)
            finally:
                with lock:
                    active[0] -= 1

        return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

    return bp
