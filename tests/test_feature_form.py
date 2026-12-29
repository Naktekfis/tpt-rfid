"""Evaluation form: phone UI, validation, station popup and versioned CSV."""

import csv
import io
import json

import pytest

from tests.conftest import admin_session
from utils import feature_form as ff
from utils.models import FeatureFeedback, db


def full_form():
    data = {}
    for qid, kind, _label, _help in ff.QUESTIONS.values():
        data["q%d" % qid] = {"yt": "Ya", "r6": "5", "role": "Pengawas"}.get(
            kind, "Ahmad" if qid == 1 else "isi"
        )
    return data


def test_form_renders_every_question(client):
    html = client.get("/p/penilaian").get_data(as_text=True)
    assert len(ff.QUESTIONS) == 41
    for qid in ff.QUESTIONS:
        assert 'name="q%d"' % qid in html
    assert "Menandakan pertanyaan wajib" in html


def test_missing_fields_rerender_and_save_nothing(client):
    data = full_form()
    del data["q5"]
    data["q4"] = "  "
    resp = client.post("/p/penilaian", data=data)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Masih ada 2 pertanyaan" in html
    assert 'value="Ahmad"' in html  # answers kept
    assert FeatureFeedback.query.count() == 0


def test_bad_choice_is_refused(client):
    data = full_form()
    data["q7"] = "7"
    client.post("/p/penilaian", data=data)
    assert FeatureFeedback.query.count() == 0


def test_valid_post_saves_one_row(client):
    resp = client.post("/p/penilaian", data=full_form())
    assert "Terima Kasih" in resp.get_data(as_text=True)
    assert FeatureFeedback.query.count() == 1


def test_csv_needs_admin_and_has_the_row(client):
    client.post("/p/penilaian", data=full_form())
    assert client.get("/admin/penilaian.csv").status_code in (302, 401)
    admin_session(client)
    resp = client.get("/admin/penilaian.csv")
    lines = resp.get_data(as_text=True).strip().splitlines()
    assert len(lines) == 2
    assert lines[1].split(",")[1] == "Ahmad"


def test_station_page_has_tab_and_qr(client):
    html = client.get("/station").get_data(as_text=True)
    assert 'id="form-open"' in html
    assert "data:image/png;base64," in html
    assert ff.TITLE in html


def test_optional_answers_can_be_omitted(client):
    data = full_form()
    for qid in ff.OPTIONAL:
        data.pop("q%d" % qid)
    resp = client.post("/p/penilaian", data=data)
    assert "Terima Kasih" in resp.get_data(as_text=True)
    saved = json.loads(FeatureFeedback.query.one().answers)
    assert saved["_version"] == 2
    assert saved["3"] == "Pengawas"
    assert all(str(qid) not in saved for qid in ff.OPTIONAL)


@pytest.mark.parametrize("role", ["", "Dosen"])
def test_role_is_required_and_validated(client, role):
    data = full_form()
    data["q3"] = role
    client.post("/p/penilaian", data=data)
    assert FeatureFeedback.query.count() == 0


def test_optional_choices_still_reject_invalid_values(client):
    data = full_form()
    data["q35"] = "Mungkin"
    client.post("/p/penilaian", data=data)
    assert FeatureFeedback.query.count() == 0


def test_csv_preserves_legacy_and_current_answers(client):
    db.session.add(
        FeatureFeedback(
            nama="Penilai Lama",
            nip="TEST-001",
            answers=json.dumps({"3": "Ya", "33": "Kritik lama"}),
        )
    )
    db.session.commit()
    client.post("/p/penilaian", data=full_form())
    admin_session(client)
    rows = list(
        csv.reader(
            io.StringIO(
                client.get("/admin/penilaian.csv")
                .get_data(as_text=True)
                .lstrip("\ufeff")
            )
        )
    )
    header, old, new = rows
    assert header[2:5] == ["nim_nip_nopeg", "peran penilai", "versi formulir"]
    assert len(header) == len(old) == len(new)
    assert old[3:6] == ["", "1", ""]
    assert new[3:6] == ["Pengawas", "2", "Ya"]
    legacy_start = next(
        i for i, label in enumerate(header) if label.startswith("Formulir lama:")
    )
    assert old[legacy_start] == "Ya"
    assert old[legacy_start + 30] == "Kritik lama"
    assert all(value == "" for value in new[legacy_start:])


def test_optional_ui_and_rating_hints(client):
    html = client.get("/p/penilaian").get_data(as_text=True)
    assert html.count("Tidak diuji") == 4
    assert html.count("1 = tidak berjalan, 6 = berjalan sangat baik") == 7
    assert "SHOULD" in html and "NICE to have" in html


def test_csv_cells_cannot_be_read_as_formulas(client):
    data = full_form()
    data["q1"] = "=1+1"
    data["q2"] = "+62"
    data["q39"] = "@SUM(A1)"
    client.post("/p/penilaian", data=data)
    admin_session(client)
    text = client.get("/admin/penilaian.csv").get_data(as_text=True).lstrip("\ufeff")
    header, row = list(csv.reader(io.StringIO(text)))
    assert row[1:3] == ["'=1+1", "'+62"]
    assert "'@SUM(A1)" in row
    assert not any(cell.startswith(("=", "+", "-", "@", "\t", "\r")) for cell in row)
