"""Phone passkey login (WebAuthn) for the station, and linking a phone.

Station: in qr_login the station shows /p/<token> as a QR (/api/station/qr).
The phone opens it, asks for options and signs with its passkey; verify starts
the station session. /t/<token> is the same for registering a passkey, from a QR
an admin opens for one student (/api/admin/phone-link/start).

The /p and /t POSTs are CSRF-exempt: the phone has no session with the app; a
fresh one-time token plus the WebAuthn challenge (bound to the origin) protect
them. They are rate-limited per client IP.
"""

from __future__ import annotations

import base64
import logging
from datetime import datetime

from flask import Blueprint, jsonify, render_template, request
from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from routes.nfc_routes import capture_owner
from utils import roster
from utils.helpers import client_ip, is_station_request, sanitize_input
from utils.models import PhoneCredential, Student, db
from utils.phone_login import qr_png

logger = logging.getLogger(__name__)

RP_NAME = "Lab Fabrikasi Teknik Fisika ITB"
PHONE_LIMIT = "10 per minute"


def first_name(student) -> str:
    return (student.get("name") or "").split(" ")[0]


def _qr(url: str) -> str:
    return "data:image/png;base64," + base64.b64encode(qr_png(url)).decode("ascii")


def _fail(error: str, code: int):
    return jsonify({"ok": False, "error": error}), code


def create_phone_blueprint(
    database, station, phone, admin_required, limiter, csrf, config
) -> Blueprint:
    bp = Blueprint("phone", __name__)
    rp_id = config["WEBAUTHN_RP_ID"]
    origin = config["WEBAUTHN_ORIGIN"]
    base_url = config["PHONE_BASE_URL"].rstrip("/")
    limit = limiter.limit(PHONE_LIMIT, key_func=client_ip)

    def _options_response(options):
        resp = jsonify({})
        resp.set_data(options_to_json(options))
        return resp

    # ---- station ----

    @bp.route("/api/station/qr", methods=["GET"])
    def station_qr():
        if not is_station_request(request):
            return jsonify({"success": False, "error": "Hanya dari layar station"}), 403
        flow = station.qr_flow()
        if flow is None:
            return jsonify({"success": False, "error": "QR login tidak aktif"}), 409
        token, left = phone.station_token(flow)
        url = base_url + "/p/" + token
        return jsonify({"url": url, "qr": _qr(url), "expires_in": round(left, 1)})

    @bp.route("/p/<token>", methods=["GET"])
    def login_page(token):
        # Consumes nothing (link previews fetch it) and names no one.
        return render_template("phone_login.html", token=token)

    def _notice(token, notice):
        # Only on the QR screen the token came from, not on the next user's.
        if station.qr_scanned(phone.station_flow(token)):
            station.qr_notice(notice)

    def _station_expired(token):
        if phone.station_status(token) == "expired":
            _notice(token, "qr_expired")
        return _fail("expired", 410)

    @bp.route("/p/<token>/options", methods=["POST"])
    @csrf.exempt
    @limit
    def login_options(token):
        if phone.station_status(token) != "valid" or not station.qr_scanned(
            phone.station_flow(token)
        ):
            return _station_expired(token)
        options = generate_authentication_options(
            rp_id=rp_id,
            allow_credentials=[],  # discoverable: the phone picks its passkey
            user_verification=UserVerificationRequirement.REQUIRED,
        )
        phone.put_challenge("p", token, options.challenge)
        return _options_response(options)

    @bp.route("/p/<token>/verify", methods=["POST"])
    @csrf.exempt
    @limit
    def login_verify(token):
        body = request.get_json(silent=True)
        challenge = phone.take_challenge("p", token)
        if challenge is None or phone.station_status(token) == "unknown":
            return _station_expired(token)
        if not isinstance(body, dict) or not isinstance(body.get("id"), str):
            return _fail("invalid", 400)
        cred = PhoneCredential.query.filter_by(credential_id=body["id"]).first()
        if cred is None or cred.revoked_at is not None:
            _notice(token, "phone_unlinked")
            return _fail("unlinked", 404)
        try:
            handle = (body.get("response") or {}).get("userHandle")
            if handle and base64url_to_bytes(handle) not in _handles(cred.student_id):
                return _fail("invalid", 400)
            verified = verify_authentication_response(
                credential=body,
                expected_challenge=challenge,
                expected_rp_id=rp_id,
                expected_origin=origin,
                credential_public_key=cred.public_key,
                credential_current_sign_count=cred.sign_count,
                require_user_verification=True,
            )
        except (WebAuthnException, ValueError, TypeError, AttributeError) as exc:
            logger.info("Phone login refused: %s", exc)
            return _fail("invalid", 400)
        student = database.get_student_by_id(cred.student_id)
        if student is None:  # soft-deleted since the link
            _notice(token, "phone_unlinked")
            return _fail("unlinked", 404)
        if not phone.consume_station(token):
            return _station_expired(token)
        cred.sign_count = verified.new_sign_count
        db.session.commit()
        if not station.start_session(
            student, via="passkey", flow=phone.station_flow(token)
        ):
            if station.in_session():
                return _fail("busy", 409)
            if database.get_student_by_id(cred.student_id) is None:
                _notice(token, "phone_unlinked")
                return _fail("unlinked", 404)
            return _fail("expired", 410)  # the station left that QR screen
        logger.info("Phone login: student %s", cred.student_id)
        return jsonify({"ok": True, "name": first_name(student)})

    # ---- linking a phone (QR from an admin) ----

    def _link_person(link):
        """{"nim", "name"} the link is for, None if expired or the account is gone.
        A registration link (no account yet) carries them itself."""
        if link is None:
            return None
        if link.student_id is None:
            return {"nim": link.nim, "name": link.name}
        return database.get_student_by_id(link.student_id)

    @bp.route("/t/<token>", methods=["GET"])
    def link_page(token):
        person = _link_person(phone.link(token))
        return render_template(
            "phone_link.html",
            token=token,
            first_name=first_name(person) if person else "",
        )

    @bp.route("/t/<token>/options", methods=["POST"])
    @csrf.exempt
    @limit
    def link_options(token):
        link = phone.link(token)
        person = _link_person(link)
        if person is None:
            return _fail("expired", 410)
        # The NIM is the passkey's user handle, so a relink on the same phone
        # replaces the old passkey there instead of adding a second one.
        options = generate_registration_options(
            rp_id=rp_id,
            rp_name=RP_NAME,
            user_name=person["nim"],
            user_id=person["nim"].encode(),
            user_display_name=person.get("name") or "",
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED,
                user_verification=UserVerificationRequirement.REQUIRED,
            ),
        )
        phone.put_challenge("t", token, options.challenge)
        return _options_response(options)

    @bp.route("/t/<token>/register", methods=["POST"])
    @csrf.exempt
    @limit
    def link_register(token):
        link = phone.link(token)
        challenge = phone.take_challenge("t", token)
        person = _link_person(link)
        if challenge is None or person is None:
            return _fail("expired", 410)
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return _fail("invalid", 400)
        try:
            verified = verify_registration_response(
                credential=body,
                expected_challenge=challenge,
                expected_rp_id=rp_id,
                expected_origin=origin,
                require_user_verification=True,
            )
        except (WebAuthnException, ValueError, TypeError, AttributeError) as exc:
            logger.info("Phone link refused: %s", exc)
            return _fail("invalid", 400)
        transports = (body.get("response") or {}).get("transports")
        credential = dict(
            credential_id=bytes_to_base64url(verified.credential_id),
            public_key=verified.credential_public_key,
            sign_count=verified.sign_count,
            transports=",".join(transports)[:100]
            if isinstance(transports, list)
            else None,
            aaguid=verified.aaguid,
        )
        if link.student_id is None:  # registering: /api/register saves it
            if not phone.finish_link(token, credential):
                return _fail("expired", 410)
            logger.info("Phone linked for a registration in progress")
            return jsonify({"ok": True, "name": first_name(person)})
        if not phone.finish_link(token):
            return _fail("expired", 410)
        save_phone(link.student_id, credential)
        db.session.commit()
        logger.info("Phone linked: student %s", link.student_id)
        return jsonify({"ok": True, "name": first_name(person)})

    # ---- admin ----

    @bp.route("/api/admin/phone-link/start", methods=["POST"])
    @admin_required
    def admin_link_start():
        """{student_id} links an existing account. While registering there is
        no account yet: {nim} (a student from the Daftar NIM) or
        {kind: "non", name} (the next NM id is reserved for it)."""
        data = request.get_json(silent=True)
        data = data if isinstance(data, dict) else {}
        if data.get("student_id") is not None:
            try:
                student = database.get_student_by_id(int(data["student_id"]))
            except (TypeError, ValueError):
                student = None
            if student is None:
                return jsonify({"success": False, "error": "Peminjam tidak ditemukan"}), 404
            token, left = phone.start_link(int(student["student_id"]), capture_owner())
        elif data.get("kind") == "non":
            name = sanitize_input(str(data.get("name") or "")).strip()
            if not name or len(name) > 200:
                return jsonify({"success": False, "error": "Isi nama lengkap dulu"}), 400
            nim = database.next_non_student_id()
            token, left = phone.start_link(None, capture_owner(), nim, name)
        else:
            nim = str(data.get("nim") or "")
            name = roster.name_for(nim) if roster.valid_nim(nim) else None
            if name is None:
                return jsonify({"success": False, "error": "NIM belum ada di Daftar NIM"}), 400
            if database.get_student_by_nim(nim):
                return jsonify({"success": False, "error": "NIM sudah terdaftar"}), 400
            token, left = phone.start_link(None, capture_owner(), nim, name)
        url = base_url + "/t/" + token
        return jsonify({"token": token, "url": url, "qr": _qr(url), "expires_in": left})

    @bp.route("/api/admin/phone-link/<token>/status", methods=["GET"])
    @admin_required
    def admin_link_status(token):
        return jsonify({"status": phone.link_status(token, capture_owner())})

    @bp.route("/api/admin/students/<int:student_id>/phone/revoke", methods=["POST"])
    @admin_required
    def admin_phone_revoke(student_id):
        revoke_phone(student_id)
        db.session.commit()
        return jsonify({"ok": True})

    return bp


def _handles(student_id: int):
    """User handles a passkey of this student may carry: the NIM, or the
    account id (passkeys made before 2026-12-18 session B)."""
    student = db.session.get(Student, int(student_id))
    return {str(student_id).encode(), (student.nim if student else "").encode()}


def save_phone(student_id: int, credential: dict) -> None:
    """Replace the student's passkey with this one (caller commits)."""
    revoke_phone(student_id)
    db.session.add(PhoneCredential(student_id=int(student_id), **credential))


def revoke_phone(student_id: int) -> None:
    """Revoke every active passkey of a student (caller commits)."""
    db.session.execute(
        db.update(PhoneCredential)
        .where(
            PhoneCredential.student_id == int(student_id),
            PhoneCredential.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.utcnow())
    )
