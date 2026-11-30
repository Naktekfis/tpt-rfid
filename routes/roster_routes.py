"""Daftar NIM (roster): admin upload, stats, and the NIM lookup of the Daftar form."""

from __future__ import annotations

import logging

from flask import Blueprint, jsonify, request

from utils import roster
from utils.helpers import sanitize_input, utc_to_wib

logger = logging.getLogger(__name__)

MAX_ROSTER_BYTES = 2 * 1024 * 1024  # a few thousand rows fit in far less


def _stats():
    s = roster.stats()
    updated = s["updated_at"]
    s["updated_at"] = utc_to_wib(updated).isoformat() if updated else None
    return s


def create_roster_blueprint(database, admin_required):
    bp = Blueprint("roster", __name__)

    @bp.route("/api/admin/roster", methods=["GET"])
    @admin_required
    def roster_stats():
        return jsonify(success=True, **_stats())

    @bp.route("/api/admin/roster", methods=["POST"])
    @admin_required
    def upload():
        f = request.files.get("file")
        if f is None or not f.filename:
            return jsonify(success=False, error="Pilih file .xlsx atau .csv"), 400
        data = f.read(MAX_ROSTER_BYTES + 1)
        if len(data) > MAX_ROSTER_BYTES:
            return jsonify(success=False, error="File terlalu besar (maks. 2 MB)"), 400
        try:
            entries, errors = roster.parse_rows(roster.read_rows(f.filename, data))
        except ValueError as exc:
            return jsonify(success=False, error=str(exc)), 400
        if not entries:
            return jsonify(
                success=False,
                error="Tidak ada NIM yang bisa dibaca dari file",
                rejected=errors[:50],
            ), 400
        added, renamed = roster.save(entries)
        logger.info(
            "Roster upload: %d new, %d renamed, %d rejected",
            added,
            renamed,
            len(errors),
        )
        return jsonify(
            success=True,
            added=added,
            renamed=renamed,
            rejected_count=len(errors),
            rejected=errors[:50],
            **_stats(),
        )

    @bp.route("/api/admin/roster/<nim>", methods=["GET"])
    @admin_required
    def lookup(nim):
        """What the Daftar form shows once the 8th digit is in."""
        nim = sanitize_input(nim)
        if not roster.valid_nim(nim):
            return jsonify(success=True, nim=nim, valid=False)
        name = roster.name_for(nim)
        taken = database.get_student_by_nim(nim)
        return jsonify(
            success=True,
            nim=nim,
            valid=True,
            in_roster=name is not None,
            name=name,
            email=roster.student_email(nim),
            taken=bool(taken),
            taken_name=taken["name"] if taken else None,
        )

    return bp
