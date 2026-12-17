"""Analitik page and its JSON (/admin/analytics, /api/admin/analytics)."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, render_template, request

from utils import analytics
from utils.helpers import get_wib_time


def _day(value):
    return date.fromisoformat(value) if value else None


def create_analytics_blueprint(admin_required):
    bp = Blueprint("analytics", __name__)

    @bp.route("/admin/analytics")
    @admin_required
    def page():
        return render_template("admin_analytics.html")

    @bp.route("/api/admin/analytics")
    @admin_required
    def data():
        try:
            start = _day(request.args.get("start"))
            end = _day(request.args.get("end")) or get_wib_time().date()
        except ValueError:
            return jsonify(success=False, error="Tanggal tidak valid"), 400
        if start and start > end:
            return jsonify(success=False, error="Tanggal awal setelah tanggal akhir"), 400
        response = jsonify(success=True, **analytics.report(start, end))
        response.headers["Cache-Control"] = "no-store"
        return response

    return bp
