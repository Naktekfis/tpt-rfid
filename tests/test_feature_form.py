"""Formulir Critical Feature: phone form, validation, station popup, admin CSV."""

from tests.conftest import admin_session
from utils import feature_form as ff
from utils.models import FeatureFeedback


def full_form():
    data = {}
    for qid, kind, _label, _help in ff.QUESTIONS.values():
        data["q%d" % qid] = {"yt": "Ya", "r6": "5"}.get(kind, "Ahmad" if qid == 1 else "isi")
    return data


def test_form_renders_every_question(client):
    html = client.get("/p/penilaian").get_data(as_text=True)
    assert len(ff.QUESTIONS) == 35
    for qid in ff.QUESTIONS:
        assert 'name="q%d"' % qid in html
    assert "Menandakan pertanyaan wajib" in html


def test_missing_fields_rerender_and_save_nothing(client):
    data = full_form()
    del data["q5"]
    data["q33"] = "  "
    resp = client.post("/p/penilaian", data=data)
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Masih ada 2 pertanyaan wajib" in html
    assert 'value="Ahmad"' in html  # answers kept
    assert FeatureFeedback.query.count() == 0


def test_bad_choice_is_refused(client):
    data = full_form()
    data["q6"] = "7"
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
