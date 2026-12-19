"""Analitik page and its JSON (/admin/analytics, /api/admin/analytics)."""

from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, Response, jsonify, render_template, request

from utils import analytics, analytics_pdf
from utils.helpers import get_wib_time


def _day(value):
    return date.fromisoformat(value) if value else None


def _period():
    """(start, end, None) from ?start=&end=, or (None, None, error response)."""
    try:
        start = _day(request.args.get("start"))
        end = _day(request.args.get("end")) or get_wib_time().date()
    except ValueError:
        return None, None, (jsonify(success=False, error="Tanggal tidak valid"), 400)
    if start and start > end:
        return None, None, (jsonify(success=False, error="Tanggal awal setelah tanggal akhir"), 400)
    if (start and start < date(2020, 1, 1)) or end > get_wib_time().date() + timedelta(days=366):
        return None, None, (jsonify(success=False, error="Rentang tanggal di luar batas"), 400)
    return start, end, None


def create_analytics_blueprint(admin_required):
    bp = Blueprint("analytics", __name__)

    @bp.route("/admin/analytics")
    @admin_required
    def page():
        return render_template("admin_analytics.html")

    @bp.route("/api/admin/analytics")
    @admin_required
    def data():
        start, end, error = _period()
        if error:
            return error
        response = jsonify(success=True, **analytics.report(start, end))
        response.headers["Cache-Control"] = "no-store"
        return response

    @bp.route("/api/admin/analytics.pdf")
    @admin_required
    def pdf():
        start, end, error = _period()
        if error:
            return error
        data = analytics.report(start, end)
        name = "laporan-analitik-%s-%s.pdf" % (data["period"]["start"], data["period"]["end"])
        return Response(
            analytics_pdf.build(data, get_wib_time()),
            mimetype="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="%s"' % name, "Cache-Control": "no-store"},
        )

    return bp
