"""
Station API: one polled state (session state + tool board + alarms), tool
type photos for the board, end/cancel a session, the station QR screen
(open/cancel; the QR itself is routes/phone_routes.py), and a hidden exit to
the desktop.

Station, database and the admin decorator are passed in by app.py so this
module does not import app. Not CSRF-exempt: the UI must send the token.
"""

from __future__ import annotations

import subprocess

from flask import Blueprint, Response, jsonify, request, session

from utils.helpers import is_station_request


def create_station_blueprint(
    database, station, admin_required, alarm_overlay_seconds: int = 30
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
    def api_station_exit_desktop():
        """Close the station browser (secret corner taps); the desktop icon reopens it.

        Open to anyone at the station screen by the owner's choice; never remotely.
        """
        if not is_station_request(request):
            return jsonify({"success": False, "error": "Hanya dari layar station"}), 403
        # Only the browser started with --kiosk (station.sh); a dev browser is left alone.
        subprocess.Popen(["pkill", "-f", "chromium.*--kiosk"])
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
