"""
Station API: one polled state (session state + tool board + alarms), tool
type photos for the board, end/cancel a session, the station QR screen
(open/cancel; the QR itself is routes/phone_routes.py), and the admin's exit
to the desktop.

Station, database and the admin decorator are passed in by app.py so this
module does not import app. Not CSRF-exempt: the UI must send the token.
"""

from __future__ import annotations

import logging
import os
import time

from flask import Blueprint, Response, current_app, jsonify, request, session

from utils.helpers import end_admin_session, is_station_request

logger = logging.getLogger(__name__)

# The app may run in a container and cannot reach the browser on the host: it
# leaves this file in instance/, and deploy/jetson/station.sh, which started the
# browser, removes the file and closes it.
EXIT_REQUEST = "exit-desktop.request"
EXIT_WAIT_SECONDS = 4.0  # station.sh looks every second


def _browser_closing() -> bool:
    """Ask station.sh to close the browser; False if nothing took the request."""
    path = os.path.join(current_app.instance_path, EXIT_REQUEST)
    try:
        with open(path, "w"):
            pass
    except OSError:
        logger.exception("Exit to desktop: cannot write %s", path)
        return False
    give_up = time.monotonic() + EXIT_WAIT_SECONDS
    while time.monotonic() < give_up:
        time.sleep(0.1)
        if not os.path.exists(path):
            return True
    try:
        os.remove(path)  # never closes a browser that is started later
    except FileNotFoundError:
        return True
    return False


def create_station_blueprint(
    database,
    station,
    admin_required,
    alarm_overlay_seconds: int = 30,
) -> Blueprint:
    bp = Blueprint("station", __name__)

    @bp.route("/api/station/state", methods=["GET"])
    def api_station_state():
        state = station.state_dict()
        board = database.get_board()
        if is_station_request(request) or session.get("admin_logged_in"):
            student = state.get("student")
            if student:
                state["student"] = {"name": student["name"], "nim": student["nim"]}
        else:
            # The public /monitor page polls this too: tools and counts only.
            state["student"] = None
            state.pop("borrowed", None)
            for tool_type in board:
                for unit in tool_type["units"]:
                    unit["borrower_name"] = unit["borrower_nim"] = None
        return jsonify(
            {
                "success": True,
                **state,
                "board": board,
                "alarms": database.get_open_alarms(),
                "alarm_overlay_seconds": alarm_overlay_seconds,
            }
        )

    @bp.route("/api/tool_type/<int:type_id>/photo", methods=["GET"])
    def api_tool_type_photo(type_id):
        result = database.get_tool_type_photo(type_id)
        if result is None:
            return jsonify({"success": False, "error": "Foto tidak ditemukan"}), 404
        photo_data, mimetype = result
        resp = Response(photo_data, mimetype=mimetype or "image/jpeg")
        resp.cache_control.max_age = 300
        return resp

    @bp.route("/api/station/end", methods=["POST"])
    def api_station_end():
        if not is_station_request(request):
            return jsonify({"success": False, "error": "Hanya dari layar station"}), 403
        if station.end():
            return jsonify({"success": True})
        return jsonify({"success": False, "error": "Tidak ada sesi aktif"}), 409

    @bp.route("/api/station/exit-desktop", methods=["POST"])
    @admin_required
    def api_station_exit_desktop():
        """Close the station browser and sign the admin out (Admin menu, station
        screen only); the desktop icon or a reboot opens it again."""
        if not is_station_request(request):
            return jsonify({"success": False, "error": "Hanya dari layar station"}), 403
        if not _browser_closing():
            return jsonify(
                {"success": False, "error": "Station tidak bisa ditutup dari sini."}
            ), 503
        end_admin_session(session)
        return jsonify({"success": True})

    @bp.route("/api/station/cancel", methods=["POST"])
    def api_station_cancel():
        if not is_station_request(request):
            return jsonify({"success": False, "error": "Hanya dari layar station"}), 403
        result = station.cancel()
        if result == "ok":
            return jsonify({"success": True})
        error = (
            "Tidak ada sesi aktif"
            if result == "no_session"
            else "Sesi sudah mencatat alat, tidak bisa dibatalkan"
        )
        return jsonify({"success": False, "error": error}), 409

    # ---- QR login screen: only the station screen itself opens it ----

    @bp.route("/api/station/qr/open", methods=["POST"])
    def api_station_qr_open():
        if not is_station_request(request):
            return jsonify({"success": False, "error": "Hanya dari layar station"}), 403
        if not station.qr_open():
            return jsonify({"success": False, "error": "QR login tidak tersedia"}), 409
        return jsonify({"success": True})

    @bp.route("/api/station/qr/cancel", methods=["POST"])
    def api_station_qr_cancel():
        if not is_station_request(request):
            return jsonify({"success": False, "error": "Hanya dari layar station"}), 403
        station.qr_cancel()
        return jsonify({"success": True})

    return bp
