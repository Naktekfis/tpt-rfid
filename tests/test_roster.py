from __future__ import annotations

import io
import zipfile

import openpyxl

import app as app_module
from tests.conftest import add_roster, admin_session, linked_phone
from utils import roster
from utils.models import RosterStudent


def xlsx(rows):
    wb = openpyxl.Workbook()
    for row in rows:
        wb.active.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_parse_header_in_either_order():
    a, errs = roster.parse_rows([["NIM", "Nama"], ["13300001", "Ani"]])
    b, _ = roster.parse_rows([["Nama Lengkap", "nim"], ["Ani", "13300001"]])
    assert a == b == {"13300001": "Ani"} and errs == []


def test_parse_without_header_uses_first_two_columns():
    entries, _ = roster.parse_rows([["13300001", "Ani"], ["", ""], ["13300002", "Budi"]])
    assert entries == {"13300001": "Ani", "13300002": "Budi"}


def test_parse_header_without_name_column():
    entries, errs = roster.parse_rows([["NIM", "Kelas"], ["13300001", "A"]])
    assert entries == {} and errs


def test_parse_rejects_bad_rows():
    entries, errs = roster.parse_rows(
        [
            ["13300001", "Ani"],
            ["13300001", "Ani lagi"],  # duplicate
            ["12300002", "Budi"],  # not 133
            ["13300003", ""],  # empty name
            ["1330004", "Cici"],  # 7 digits
        ]
    )
    assert entries == {"13300001": "Ani"} and len(errs) == 4


def test_read_rows_excel_numeric_nim():
    data = xlsx([["NIM", "Nama"], [13321001, "Ani"], [13321002.0, "Budi"], ["13321003", "Cici"]])
    entries, errs = roster.parse_rows(roster.read_rows("daftar.XLSX", data))
    assert entries == {"13321001": "Ani", "13321002": "Budi", "13321003": "Cici"}
    assert errs == []


def test_read_rows_csv_and_bad_files():
    rows = roster.read_rows("a.csv", b"NIM;Nama\n13300001;Ani\n")
    assert rows == [["NIM", "Nama"], ["13300001", "Ani"]]
    for name, data in (("a.txt", b"x"), ("a.xlsx", b"not a zip"), ("a.csv", b"\xff\xfe")):
        try:
            roster.read_rows(name, data)
        except ValueError:
            continue
        raise AssertionError(name)


def test_save_adds_renames_and_never_deletes(app):
    assert roster.save({"13300001": "Ani", "13300002": "Budi"}) == (2, 0)
    assert roster.save({"13300001": "Ani B", "13300002": "Budi"}) == (0, 1)
    assert roster.save({"13300003": "Cici"}) == (1, 0)
    assert RosterStudent.query.count() == 3
    assert roster.name_for("13300001") == "Ani B" and roster.name_for("13399999") is None


def test_stats_counts_registered_not_deleted(database):
    add_roster("13300001", "13300002", "13300003")
    assert roster.stats()["registered"] == 0
    a = database.create_student(dict(name="A", nim="13300001", email="a@x.id", phone="", rfid_uid="U1"))
    database.create_student(dict(name="B", nim="13300002", email="b@x.id", phone="", rfid_uid="U2"))
    database.create_student(dict(name="Z", nim="13399999", email="z@x.id", phone="", rfid_uid="U3"))
    s = roster.stats()
    assert (s["total"], s["registered"], s["unregistered"]) == (3, 2, 1)
    assert database.delete_student(a["student_id"]) == "ok"
    s = roster.stats()
    assert (s["registered"], s["unregistered"]) == (1, 2)


def test_roster_routes_need_admin(client):
    assert client.get("/api/admin/roster").status_code == 401
    assert client.post("/api/admin/roster").status_code == 401
    assert client.get("/api/admin/roster/13300001").status_code == 401


def upload(client, data, name):
    return client.post(
        "/api/admin/roster",
        data={"file": (io.BytesIO(data), name)},
        content_type="multipart/form-data",
    )


def test_upload_reports_added_renamed_rejected(client):
    admin_session(client)
    data = xlsx([["NIM", "Nama"], ["13300001", "Ani"], ["12300002", "Budi"]])
    body = upload(client, data, "r.xlsx").get_json()
    assert body["success"] and (body["added"], body["renamed"], body["rejected_count"]) == (1, 0, 1)
    assert body["total"] == 1 and len(body["rejected"]) == 1
    again = upload(client, xlsx([["13300001", "Ani Baru"]]), "r.xlsx").get_json()
    assert (again["added"], again["renamed"]) == (0, 1)
    assert client.get("/api/admin/roster").get_json()["total"] == 1


def test_upload_refuses_bad_files(client):
    admin_session(client)
    assert client.post("/api/admin/roster").status_code == 400  # no file
    assert upload(client, b"x", "r.txt").status_code == 400
    assert upload(client, b"x" * (2 * 1024 * 1024 + 1), "r.csv").status_code == 400
    assert upload(client, b"NIM,Nama\n12,x\n", "r.csv").status_code == 400  # nothing usable


def test_lookup_fields(client, database):
    admin_session(client)
    add_roster("13300001", name="Ani")
    add_roster("13300002", name="Budi")
    database.create_student(dict(name="Budi", nim="13300002", email="b@x.id", phone="", rfid_uid="U2"))
    get = lambda nim: client.get(f"/api/admin/roster/{nim}").get_json()  # noqa: E731
    assert get("12345678")["valid"] is False
    ok = get("13300001")
    assert (ok["valid"], ok["in_roster"], ok["name"], ok["email"], ok["taken"]) == (
        True, True, "Ani", "13300001@mahasiswa.itb.ac.id", False)
    assert get("13399999")["in_roster"] is False
    assert get("13300002")["taken"] is True


def test_register_rules(client, database):
    data = {"nim": "13300001"}
    assert client.post("/api/register", data=data).status_code == 401
    admin_session(client)
    assert client.post("/api/register", data=data).status_code == 400  # not in roster
    add_roster("12300002")
    assert client.post("/api/register", data={"nim": "12300002"}).status_code == 400  # not 133
    add_roster("13300001", name="Ani Roster")
    token = client.post("/api/nfc/registration/start").get_json()["token"]
    app_module.nfc_reader.simulate_scan("01020304")
    res = client.post("/api/register", data=dict(data, phone_token=linked_phone(client, data["nim"]), nfc_token=token, name="Spoof", email="x@y.z"))
    assert res.status_code == 200
    s = database.get_student_by_nim("13300001")
    assert (s["name"], s["email"], s["phone"]) == ("Ani Roster", "13300001@mahasiswa.itb.ac.id", "")


def test_read_rows_row_cap():
    rows = [[f"{13300000 + i}", "A"] for i in range(roster.MAX_ROWS)]
    assert len(roster.read_rows("a.xlsx", xlsx(rows))) == roster.MAX_ROWS
    for name, data in (
        ("a.xlsx", xlsx(rows + [["13399999", "B"]])),
        ("a.csv", "\n".join(f"{r[0]},A" for r in rows + [["13399999"]]).encode()),
    ):
        try:
            roster.read_rows(name, data)
        except ValueError:
            continue
        raise AssertionError(name)


def test_upload_refuses_zip_bomb_and_no_sheet(client):
    admin_session(client)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("big.xml", b"0" * (roster.MAX_UNZIPPED + 1))
    assert len(buf.getvalue()) < 2 * 1024 * 1024
    assert upload(client, buf.getvalue(), "r.xlsx").status_code == 400
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    wb.create_chartsheet()
    out = io.BytesIO()
    wb.save(out)
    assert upload(client, out.getvalue(), "r.xlsx").status_code == 400
