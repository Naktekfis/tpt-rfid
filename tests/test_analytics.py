"""Analitik numbers on a small synthetic week (WIB Mon 7 Dec 2026 to Sun 13 Dec)."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from tests.conftest import add_roster, admin_session
from utils import analytics, analytics_pdf
from utils.models import Student, Tool, ToolType, Transaction, db

NOW = datetime(2026, 12, 20)


def utc(d, h, m=0):
    """WIB 2026-12-d h:m as stored UTC."""
    return datetime(2026, 12, d, h, m) - timedelta(hours=7)


def seed():
    add_roster("13323018", "13324001", "13325000")
    solder, multi = ToolType(name="Solder"), ToolType(name="Multimeter")
    db.session.add_all([solder, multi, ToolType(name="Obeng set")])
    db.session.flush()
    tools = {}
    for name, tt, n in (("Solder #1", solder, 1), ("Multimeter #1", multi, 1), ("Multimeter #2", multi, 2)):
        tools[name] = Tool(name=name, rfid_uid="E" + name[-1] + tt.name, type_id=tt.id, unit_no=n)
    a = Student(name="Ani", nim="13323018", email="a@x", phone="")
    b = Student(name="Budi", nim="13324001", email="b@x", phone="")
    db.session.add_all(list(tools.values()) + [a, b])
    db.session.flush()

    def loan(st, tool, start, end):
        db.session.add(Transaction(student_id=st.id, student_name=st.name, tool_id=tools[tool].id, tool_name=tool,
                                   borrow_time=start, return_time=end, due_at=start + timedelta(days=1),
                                   status="returned"))

    prev = datetime(2026, 11, 30, 2)  # Mon 30 Nov 09.00 WIB, previous week
    loan(a, "Solder #1", prev, prev + timedelta(hours=1))
    loan(a, "Solder #1", utc(7, 9), utc(7, 11))
    loan(b, "Solder #1", utc(8, 9), utc(9, 12))  # 27 h: late
    loan(a, "Multimeter #1", utc(7, 10), utc(7, 12))
    loan(b, "Multimeter #2", utc(7, 11), utc(7, 13))  # both multimeters out at 11.00
    db.session.commit()


def test_angkatan_from_nim():
    assert analytics.angkatan("13323018") == "2023"
    assert analytics.angkatan("13324001") == "2024"


def test_open_seconds_weekdays_and_hours_only():
    sat, mon = utc(12, 0), utc(14, 0)
    assert analytics.open_seconds(sat, mon) == 0
    assert analytics.open_seconds(utc(7, 5), utc(7, 20)) == 11 * 3600
    assert analytics.open_seconds(utc(7, 12), utc(7, 10)) == 0


def test_report_week(app):
    seed()
    r = analytics.report(date(2026, 12, 7), date(2026, 12, 13), now=NOW)
    al, pm = r["alat"], r["peminjam"]

    assert al["kpi"]["loans"] == 4 and al["kpi"]["loans_prev"] == 1
    assert al["kpi"]["units"] == 3 and al["kpi"]["out_now"] == 0
    assert al["kpi"]["peak"] == {"day": 0, "hour": 9}
    types = {t["name"]: t for t in al["types"]}
    assert types["Solder"] == {"name": "Solder", "units": 1, "loans": 2, "usage": 29, "empty": 2,
                               "empty_seconds": 16 * 3600, "avg_seconds": (2 + 27) * 3600 // 2, "late": 1}
    assert types["Multimeter"]["empty_seconds"] == 3600
    assert types["Multimeter"]["empty"] == 1 and types["Multimeter"]["usage"] == 4
    assert types["Obeng set"]["units"] == 0 and al["types"][-1]["name"] == "Obeng set"
    assert al["kpi"]["empty"] == 3 and al["kpi"]["empty_worst"] == {"name": "Solder", "empty": 2}
    assert al["notes"] == [{"tag": "Belum ada unit", "name": "Obeng set",
                            "text": "jenis ini sudah terdaftar tetapi belum punya unit, jadi belum bisa dipinjam."}]
    assert al["never_units"] == []
    assert al["heat"][0][2:5] == [1, 1, 1] and al["heat"][1][2] == 1
    assert al["trend"][-1] == {"week": "2026-12-07", "loans": 4} and al["trend"][-2]["loans"] == 1
    assert al["top_units"][0] == {"name": "Solder #1", "loans": 2, "last": "2026-12-08T09:00", "id": 1}

    k = pm["kpi"]
    assert (k["active"], k["roster"], k["new"], k["on_time"], k["on_time_prev"]) == (2, 3, 1, 75, 100)
    assert [s["name"] for s in pm["new_list"]] == ["Budi"]
    assert pm["late"] == [{"name": "Budi", "nim": "13324001", "late": 1, "loans": 2}]
    assert pm["years"] == [{"year": "2025", "students": 1, "active": 0},
                           {"year": "2024", "students": 1, "active": 1},
                           {"year": "2023", "students": 1, "active": 1}]
    assert pm["longest"][0]["seconds"] == 27 * 3600


def test_report_empty_period_and_all(app):
    seed()
    empty = analytics.report(date(2027, 1, 4), date(2027, 1, 10), now=NOW)
    assert empty["alat"]["kpi"]["loans"] == 0 and empty["peminjam"]["kpi"]["on_time"] is None
    assert empty["alat"]["top_units"] == [] and len(empty["alat"]["rare_units"]) == 3
    assert sorted(empty["alat"]["never_units"]) == ["Multimeter #1", "Multimeter #2", "Solder #1"]
    assert [n["tag"] for n in empty["alat"]["notes"]].count("Tidak pernah dipinjam") == 3
    assert empty["alat"]["kpi"]["peak"] is None
    every = analytics.report(None, date(2026, 12, 13), now=NOW)
    assert every["period"]["start"] == "2026-11-30" and every["period"]["compare"] is False
    assert every["alat"]["kpi"]["loans_prev"] is None


def test_api(client):
    assert client.get("/api/admin/analytics").status_code in (302, 401, 403)
    admin_session(client)
    assert client.get("/api/admin/analytics?start=2026-12-10&end=2026-12-01").status_code == 400
    assert client.get("/api/admin/analytics?start=kemarin").status_code == 400
    body = client.get("/api/admin/analytics?start=2026-12-01&end=2026-12-07").get_json()
    assert body["success"] and set(body) >= {"period", "alat", "peminjam"}
    pdf = client.get("/api/admin/analytics.pdf?start=2026-12-01&end=2026-12-07")
    assert pdf.status_code == 200 and pdf.mimetype == "application/pdf" and pdf.data.startswith(b"%PDF")
    assert 'filename="laporan-analitik-2026-12-01-2026-12-07.pdf"' in pdf.headers["Content-Disposition"]
    assert client.get("/api/admin/analytics.pdf?start=kemarin").status_code == 400


def test_notes_busy_late_and_never(app):
    """Sering habis, Sering terlambat and Tidak pernah dipinjam (with the busier sibling)."""
    seed()
    st = Student.query.first()
    solder = Tool.query.filter_by(name="Solder #1").one()
    m1 = Tool.query.filter_by(name="Multimeter #1").one()
    for d in (14, 15, 16, 17, 18):
        for h in (8, 13):  # Solder out 08-12 and 13-17 every day, late every time
            db.session.add(Transaction(student_id=st.id, student_name=st.name, tool_id=solder.id, tool_name=solder.name,
                                       borrow_time=utc(d, h), return_time=utc(d, h + 4), due_at=utc(d, h + 1),
                                       status="returned"))
    db.session.add(Transaction(student_id=st.id, student_name=st.name, tool_id=m1.id, tool_name=m1.name,
                               borrow_time=utc(14, 9), return_time=utc(14, 10), due_at=utc(15, 9), status="returned"))
    db.session.commit()
    notes = {n["tag"]: n for n in analytics.report(date(2026, 12, 14), date(2026, 12, 18), now=NOW)["alat"]["notes"]}
    assert notes["Sering habis"]["name"] == "Solder"
    assert "10 kali" in notes["Sering habis"]["text"] and "total 40 jam (73% dari jam buka lab)" in notes["Sering habis"]["text"]
    assert notes["Sering terlambat"]["text"].startswith("10 dari 10 peminjaman")
    assert notes["Tidak pernah dipinjam"] == {
        "tag": "Tidak pernah dipinjam", "name": "Multimeter #2",
        "text": "tidak dipinjam sama sekali dalam periode ini, sementara Multimeter #1 dipinjam 1 kali."}


def test_pdf_three_pages(app):
    seed()
    data = analytics.report(date(2026, 12, 7), date(2026, 12, 13), now=NOW)
    pdf = analytics_pdf.build(data, datetime(2026, 12, 18, 10, 42))
    assert pdf.startswith(b"%PDF") and len(pdf) > 5000
    assert b"/Count 3" in pdf  # the page tree: three pages


def test_deleted_unit_loans_not_counted_per_type(app):
    seed()
    Tool.query.filter_by(name="Multimeter #2").update({"status": "deleted"})
    db.session.commit()
    r = analytics.report(date(2026, 12, 7), date(2026, 12, 13), now=NOW)
    types = {t["name"]: t for t in r["alat"]["types"]}
    assert types["Multimeter"]["units"] == 1 and types["Multimeter"]["loans"] == 1


def test_api_rejects_absurd_dates(client):
    admin_session(client)
    assert client.get("/api/admin/analytics?start=0001-01-01").status_code == 400
    assert client.get("/api/admin/analytics?end=9999-12-31").status_code == 400
