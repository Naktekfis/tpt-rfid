"""NFC capture API; UIDs stay on the server and POSTs retain CSRF protection."""

from __future__ import annotations

import logging
import secrets

from flask import Blueprint, jsonify, request, session

from utils.helpers import is_station_request
from utils.nfc_reader import normalize_uid
from utils.nfc_service import NFCCaptureError

logger = logging.getLogger(__name__)


def capture_owner():
    if "nfc_owner" not in session:
        session["nfc_owner"] = secrets.token_urlsafe(24)
    return session["nfc_owner"]


REMOTE_READER = "Kartu dibaca di layar station atau dengan HP admin."


def create_nfc_blueprint(service, database, admin_required, limiter):
    bp = Blueprint("nfc", __name__)

    @bp.route("/api/nfc/registration/start", methods=["POST"])
    @admin_required
    def start():
        """KTM-checked capture; registration is admin-only (the admin form uses
        /api/admin/cards/start, which reads any chip). Station screen only."""
        if not is_station_request(request):
            return jsonify(success=False, error=REMOTE_READER), 403
        try:
            token = service.start(capture_owner())
            return jsonify(success=True, token=token)
        except NFCCaptureError as exc:
            return jsonify(success=False, error=str(exc)), 409

    @bp.route("/api/nfc/registration", methods=["GET"])
    def status():
        return jsonify(
            success=True,
            ready=service.ready(capture_owner()),
            rejected=service.rejection(capture_owner()),
            connected=service.reader.status().get("connected", False),
        )

    @bp.route("/api/nfc/registration/cancel", methods=["POST"])
    def cancel():
        data = request.get_json(silent=True) or {}
        if isinstance(data, dict):
            service.cancel(capture_owner(), str(data.get("nfc_token", "")))
        return jsonify(success=True)

    @bp.route("/api/admin/students/<int:student_id>/nfc", methods=["POST"])
    @admin_required
    def bind(student_id):
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify(success=False, error="Payload tidak valid"), 400

        def bind_card(uid):
            database.bind_student_nfc(student_id, uid, service.policy)

        try:
            service.submit(
                capture_owner(), str(data.get("nfc_token", "")), bind_card, bind=True
            )
            return jsonify(success=True)
        except (NFCCaptureError, ValueError) as exc:
            return jsonify(success=False, error=str(exc)), 409

    @bp.route("/api/admin/nfc/phone-capture", methods=["POST"])
    @limiter.limit("10 per minute")
    @admin_required
    def phone_capture():
        """A card an admin read with a phone (Web NFC serialNumber, "ff:4e:..").
        Same capture token as the reader; the chip is learnt on the first tap."""
        data = request.get_json(silent=True) or {}
        raw = data.get("uid") if isinstance(data, dict) else None
        try:
            if not isinstance(raw, str):
                raise ValueError
            uid = normalize_uid(raw.replace(":", ""))
        except ValueError:
            return jsonify(success=False, error="Nomor kartu tidak valid"), 400
        technologies = data.get("technologies")
        if isinstance(technologies, list):  # app bridge only; Web NFC sends none
            names = sorted(str(t).rsplit(".", 1)[-1] for t in technologies)[:8]
            logger.info("Phone card read: %s", ",".join(names))
            if "NfcA" not in names:
                # The station RC522 reads ISO 14443 Type A only; a Type B card
                # (e.g. e-KTP) would register but never open the station.
                return jsonify(
                    success=False,
                    error="Kartu ini tidak dapat dibaca pembaca station. Pakai kartu lain.",
                ), 400
        if database.get_student_by_nfc(uid):
            return jsonify(
                success=False, error="Kartu ini sudah dipakai peminjam lain", used=True
            ), 409
        return jsonify(success=True, token=service.start_phone(capture_owner(), uid))

    @bp.route("/api/admin/students/<int:student_id>/nfc/reset", methods=["POST"])
    @admin_required
    def reset_profile(student_id):
        """Reset sidik kartu: the next station tap learns the chip again."""
        if not database.reset_nfc_profile(student_id):
            return jsonify(success=False, error="Mahasiswa belum punya KTM"), 404
        return jsonify(success=True)

    @bp.route("/api/admin/students/<int:student_id>/nfc/release", methods=["POST"])
    @admin_required
    def release(student_id):
        """Lepas kartu: unbind it (and its chip fingerprint) so it can be
        registered again; the account is incomplete until a new card."""
        if not database.release_student_nfc(student_id):
            return jsonify(success=False, error="Peminjam belum punya kartu"), 404
        return jsonify(success=True)

    @bp.route("/api/admin/cards/start", methods=["POST"])
    @admin_required
    def start_card():
        # No card registration from a PC: a remote admin reads with its phone.
        if not is_station_request(request):
            return jsonify(success=False, error=REMOTE_READER), 403
        try:
            token = service.start(capture_owner(), any_card=True)
            return jsonify(success=True, token=token)
        except NFCCaptureError as exc:
            return jsonify(success=False, error=str(exc)), 409

    return bp
