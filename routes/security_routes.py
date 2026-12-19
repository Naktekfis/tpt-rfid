"""Admin-only security history and private camera evidence."""
from __future__ import annotations

from flask import Blueprint, Response, jsonify, render_template, request, send_file


def create_security_blueprint(service, database, admin_required, gate=None):
    bp = Blueprint("security", __name__)

    @bp.route("/admin/security")
    @admin_required
    def page():
        return render_template("admin_security.html")

    @bp.route("/api/admin/security")
    @admin_required
    def events():
        alarms = database.get_alarm_history(limit=100)
        # Rack-gate audit clips are found through instance/rack_gate.jsonl.
        history = [e for e in service.store.events() if e["kind"] != "rack_gate_hold"]
        response = jsonify(success=True, condition=service.condition,
                           events=history, alarms=alarms,
                           evidence_storage_error=bool(service.storage_error),
                           storage={"used": service.store.used_bytes(),
                                    "limit": service.store.max_storage_bytes})
        response.headers["Cache-Control"] = "no-store"
        return response

    @bp.route("/api/admin/markers")
    @admin_required
    def markers():
        """Open "Diambil tanpa izin" markers with a link to their clip."""
        result = database.get_open_markers()
        if result:  # events() reads every record: only when there is a marker
            clips = {
                e.get("alarm_id"): e["event_id"]
                for e in service.store.events(limit=500)
                if e.get("kind") == "tool_alarm"
                and (e.get("clip") or {}).get("status") == "captured"
            }
        for marker in result:
            event_id = clips.get(marker.pop("alarm_id"))
            marker["clip_url"] = "/admin/security#clip-" + event_id if event_id else None
        response = jsonify(success=True, markers=result)
        response.headers["Cache-Control"] = "no-store"
        return response

    @bp.route("/api/admin/security/events/<event_id>/photo")
    @admin_required
    def photo(event_id):
        path = service.store.photo_path(event_id)
        if path is None:
            return jsonify(success=False, error="Foto tidak tersedia"), 404
        response = send_file(str(path.resolve()), mimetype="image/jpeg", conditional=False)
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @bp.route("/api/admin/security/events/<event_id>/clip/<int:index>")
    @admin_required
    def clip_frame(event_id, index):
        path = service.store.clip_frame_path(event_id, index)
        if path is None:
            return jsonify(success=False, error="Klip tidak tersedia"), 404
        response = send_file(str(path.resolve()), mimetype="image/jpeg", conditional=False)
        # Frames never change once stored: let the player reuse them.
        response.headers["Cache-Control"] = "private, max-age=3600"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @bp.route("/api/admin/security/events/<event_id>/ack", methods=["POST"])
    @admin_required
    def acknowledge(event_id):
        if not service.store.acknowledge(event_id):
            return jsonify(success=False, error="Kejadian tidak ditemukan"), 404
        return jsonify(success=True)

    @bp.route("/api/admin/security/rack-gate")
    @admin_required
    def rack_gate():
        if gate is None:
            return jsonify(success=False, error="Gerbang kamera tidak aktif"), 404
        zones = getattr(gate.activity, "zones", None)
        response = jsonify(success=True, zones=zones, **gate.diagnostics())
        response.headers["Cache-Control"] = "no-store"
        return response

    @bp.route("/api/admin/security/rack-gate/view.jpg")
    @admin_required
    def rack_gate_view():
        jpeg = gate.activity.overlay_jpeg() if gate is not None else None
        if jpeg is None:
            return jsonify(success=False, error="Kamera tidak tersedia"), 404
        response = Response(jpeg, mimetype="image/jpeg")
        response.headers["Cache-Control"] = "no-store, private"
        return response

    @bp.route("/api/admin/security/rack-gate/zones", methods=["POST"])
    @admin_required
    def rack_gate_zones():
        if gate is None or not gate.activity.enabled:
            return jsonify(success=False, error="Gerbang kamera tidak aktif"), 409
        try:
            gate.activity.save_zones(request.get_json(silent=True))
        except ValueError as exc:
            return jsonify(success=False, error=str(exc)), 400
        except RuntimeError as exc:
            return jsonify(success=False, error=str(exc)), 409
        return jsonify(success=True)

    return bp
