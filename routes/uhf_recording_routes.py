"""Admin "Perekaman UHF": JSONL recording of every UHF round, rack layout,
and experiment mode (presence handling paused, admin PIN required)."""

from __future__ import annotations

import logging

from flask import Blueprint, jsonify, render_template, request, send_file

from utils.experiment_mode import DEFAULT_MINUTES
from utils.uhf_recorder import MAX_TEXT

logger = logging.getLogger(__name__)


def _text(data: dict, key: str):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value.strip()) > MAX_TEXT:
        return None
    return value.strip()


def create_uhf_recording_blueprint(
    recorder,
    experiment,
    station,
    database,
    verify_pin,
    admin_required,
    limiter,
    presence_limit=lambda epc: (0.0, False),
):
    """`presence_limit(epc)` -> (missing deadline s, unreliable) for the table."""
    bp = Blueprint("uhf_recording", __name__)

    def bad(message: str, code: int = 400):
        return jsonify(success=False, error=message), code

    def body() -> dict:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    @bp.route("/admin/uhf-recording")
    @admin_required
    def page():
        return render_template("admin_uhf_recording.html")

    @bp.route("/api/admin/uhf-recording/state")
    @admin_required
    def state():
        left = experiment.remaining()
        return jsonify(
            success=True,
            **recorder.state(),
            experiment={"active": left is not None, "remaining_s": left},
        )

    @bp.route("/api/admin/uhf-recording/tools")
    @admin_required
    def tools():
        layout = recorder.layout.snapshot()
        items = [
            dict(t, **recorder.layout.tool(t["tool_id"]))
            for t in database.get_tool_tags()
        ]
        for item in items:
            limit, unreliable = presence_limit(item["epc"])
            item["limit_s"], item["unreliable"] = round(limit, 2), unreliable
        return jsonify(
            success=True,
            rack_width_cm=layout["rack_width_cm"],
            row_gap_cm=layout["row_gap_cm"],
            tools=items,
        )

    @bp.route("/api/admin/uhf-recording/layout", methods=["POST"])
    @admin_required
    def layout():
        valid = {str(t["tool_id"]) for t in database.get_tool_tags()}
        try:
            recorder.update_layout(body(), valid)
        except ValueError as exc:
            return bad("Tata letak tidak valid: {}".format(exc))
        return jsonify(success=True)

    @bp.route("/api/admin/uhf-recording/start", methods=["POST"])
    @admin_required
    def start():
        data = body()
        label, note = _text(data, "label"), _text(data, "note")
        if label is None or note is None:
            return bad("Label dan catatan maksimal {} karakter".format(MAX_TEXT))
        try:
            name = recorder.start(label, note)
        except RuntimeError:
            return bad("Rekaman sudah berjalan", 409)
        except OSError as exc:
            return bad(str(exc), 507)
        return jsonify(success=True, file=name)

    @bp.route("/api/admin/uhf-recording/stop", methods=["POST"])
    @admin_required
    def stop():
        if not recorder.stop("stop"):
            return bad("Tidak ada rekaman yang berjalan", 409)
        return jsonify(success=True)

    @bp.route("/api/admin/uhf-recording/label", methods=["POST"])
    @admin_required
    def label():
        data = body()
        label, note = _text(data, "label"), _text(data, "note")
        if label is None or note is None:
            return bad("Label dan catatan maksimal {} karakter".format(MAX_TEXT))
        if not recorder.event("label", label=label, note=note):
            return bad("Tidak ada rekaman yang berjalan", 409)
        return jsonify(success=True)

    @bp.route("/api/admin/uhf-recording/event", methods=["POST"])
    @admin_required
    def event():
        text = _text(body(), "text")
        if not text:
            return bad("Tulis apa yang terjadi (maksimal {} karakter)".format(MAX_TEXT))
        if not recorder.event("marker", text=text):
            return bad("Tidak ada rekaman yang berjalan", 409)
        return jsonify(success=True)

    @bp.route("/api/admin/uhf-recording/sessions")
    @admin_required
    def sessions():
        return jsonify(success=True, sessions=recorder.sessions())

    @bp.route("/api/admin/uhf-recording/sessions/<name>")
    @admin_required
    def download(name):
        path = recorder.path(name)
        if path is None:
            return bad("File tidak ditemukan", 404)
        return send_file(
            path,
            mimetype="application/x-ndjson",
            as_attachment=True,
            download_name=name,
        )

    @bp.route("/api/admin/uhf-recording/experiment", methods=["POST"])
    @limiter.limit("5 per minute")
    @admin_required
    def experiment_on():
        data = body()
        pin = data.get("pin", "")
        if not isinstance(pin, str) or not verify_pin(pin):
            logger.warning("Experiment mode: wrong admin PIN")
            return bad("PIN salah", 401)
        minutes = data.get("minutes", DEFAULT_MINUTES)
        if isinstance(minutes, bool) or not isinstance(minutes, (int, float)):
            return bad("Durasi tidak valid")
        if station.in_session():
            return bad(
                "Sesi peminjaman sedang berjalan di station. Tunggu sampai selesai.", 409
            )
        try:
            experiment.activate(minutes)
        except ValueError:
            return bad("Durasi tidak valid")
        return jsonify(success=True)

    @bp.route("/api/admin/uhf-recording/experiment/stop", methods=["POST"])
    @admin_required
    def experiment_off():
        experiment.deactivate()
        return jsonify(success=True)

    return bp
