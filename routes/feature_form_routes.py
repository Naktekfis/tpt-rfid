"""Formulir Critical Feature: public phone form (/p/penilaian), station QR, admin CSV.

The dosen/penilai scans the station popup's QR and fills the form on their own
phone, with no login. The POST keeps CSRF on (the form carries the token) and is
rate-limited per client IP. Results leave only through /admin/penilaian.csv.
"""

from __future__ import annotations

import base64
import csv
import io
from functools import lru_cache
from urllib.parse import urlsplit

from flask import Blueprint, Response, render_template, request

from utils import feature_form as ff
from utils.helpers import client_ip, utc_to_wib
from utils.phone_login import qr_png

FORM_PATH = "/p/penilaian"


@lru_cache(maxsize=4)
def _qr_uri(url: str) -> str:
    return "data:image/png;base64," + base64.b64encode(qr_png(url)).decode("ascii")


def create_feature_form_blueprint(
    database, admin_required, limiter, config
) -> Blueprint:
    bp = Blueprint("feature_form", __name__)
    base_url = (config.get("PHONE_BASE_URL") or "").rstrip("/")

    def form_url() -> str:
        return (base_url or request.host_url.rstrip("/")) + FORM_PATH

    @bp.app_context_processor
    def station_popup():
        def guidebook_popup():
            url = config.get("GUIDEBOOK_URL", "")
            try:
                target = urlsplit(url)
            except ValueError:
                return "", ""
            if target.scheme != "https" or not target.hostname:
                return "", ""
            return url, _qr_uri(url)

        # Called by station.html only; the QR images are cached per URL.
        return {
            "feature_form_popup": lambda: (form_url(), _qr_uri(form_url())),
            "guidebook_popup": guidebook_popup,
        }

    def _page(answers=None, bad=()):
        return render_template(
            "feature_form.html", ff=ff, answers=answers or {}, bad=set(bad)
        )

    @bp.route(FORM_PATH, methods=["GET"])
    def form_page():
        return _page()

    @bp.route(FORM_PATH, methods=["POST"])
    @limiter.limit("10 per minute", key_func=client_ip)
    def form_submit():
        answers, bad = ff.validate(request.form)
        if bad:
            return _page(answers, bad)
        database.add_feature_feedback(
            answers[1],
            answers[2],
            ff.encode(answers),
            request.headers.get("User-Agent"),
        )
        return render_template(
            "feature_form_done.html", nama=answers[1], nip=answers[2]
        )

    @bp.route("/admin/penilaian.csv", methods=["GET"])
    @admin_required
    def results_csv():
        out = io.StringIO()
        w = csv.writer(out)
        results = database.list_feature_feedback()
        include_legacy = any(ff.is_legacy(r.answers) for r in results)
        w.writerow(ff.csv_header(include_legacy))
        for r in results:
            w.writerow(
                ff.csv_row(
                    utc_to_wib(r.created_at), r.nama, r.nip, r.answers, include_legacy
                )
            )
        return Response(
            "\ufeff" + out.getvalue(),  # BOM so Excel reads UTF-8
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=penilaian.csv"},
        )

    return bp
