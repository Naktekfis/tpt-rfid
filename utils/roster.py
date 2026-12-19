"""Student roster: the NIM + name list the admin uploads (.xlsx or .csv).

A header row naming "NIM" and "Nama" picks the columns; without one the first
column is the NIM and the second the name. Upload only adds or renames, never
deletes, so the same file can be uploaded again each semester.
"""

from __future__ import annotations

import csv
import io
import zipfile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from sqlalchemy import func

from utils.helpers import sanitize_input, validate_nim
from utils.models import DeletedStudent, RosterStudent, Student, db

# shortcut: reminders go to the ITB student address, not one the student
# chose; add an email field to registration if students need another address.
EMAIL_DOMAIN = "mahasiswa.itb.ac.id"


def student_email(nim: str) -> str:
    return f"{nim}@{EMAIL_DOMAIN}"


def valid_nim(nim: str) -> bool:
    """Lab students only: 8 digits starting 133 (Teknik Fisika).
    shortcut: other prefixes are refused; widen this if other programmes join."""
    return validate_nim(nim) and nim.startswith("133")


def _text(value) -> str:
    # Excel stores a NIM typed as a number as 13321001 or 13321001.0.
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return "" if value is None else str(value).strip()


MAX_ROWS = 5000  # one department; also stops a sheet that declares millions of rows
MAX_UNZIPPED = 20 * 1024 * 1024
MAX_RATIO = 100


def _check_zip(data: bytes) -> None:
    """Refuse a decompression bomb before openpyxl inflates anything."""
    try:
        infos = zipfile.ZipFile(io.BytesIO(data)).infolist()
    except zipfile.BadZipFile as exc:
        raise ValueError("File Excel tidak dapat dibaca") from exc
    if sum(i.file_size for i in infos) > MAX_UNZIPPED or any(
        # small parts of a real workbook (empty styled rows) can compress far past 100x
        i.file_size > 1024 * 1024 and i.file_size > MAX_RATIO * max(i.compress_size, 1)
        for i in infos
    ):
        raise ValueError("File Excel tidak wajar (isi terlalu besar setelah dibuka)")


def _capped(rows) -> list:
    out = []
    for row in rows:
        if len(out) >= MAX_ROWS:
            raise ValueError(f"Terlalu banyak baris (maks. {MAX_ROWS})")
        out.append(row)
    return out


def read_rows(filename: str, data: bytes) -> list:
    """Cell text of every row. Raises ValueError for an unreadable file."""
    name = filename.lower()
    if name.endswith(".xlsx"):
        _check_zip(data)
        try:
            wb = openpyxl.load_workbook(
                io.BytesIO(data), read_only=True, data_only=True
            )
        except (
            zipfile.BadZipFile,
            InvalidFileException,
            KeyError,
            OSError,
            AttributeError,
        ) as exc:
            raise ValueError("File Excel tidak dapat dibaca") from exc
        try:
            if wb.active is None:
                raise ValueError("Sheet tidak ditemukan")
            return _capped(
                (
                    [_text(c) for c in row]
                    for row in wb.active.iter_rows(values_only=True)
                )
            )
        finally:
            wb.close()
    if name.endswith(".csv"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("File CSV harus UTF-8") from exc
        try:  # Excel in an Indonesian locale saves CSV with ";"
            dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return _capped(
            [c.strip() for c in row] for row in csv.reader(io.StringIO(text), dialect)
        )
    raise ValueError("File harus .xlsx atau .csv")


def parse_rows(rows: list):
    """({nim: name}, [error text]) from the rows of an upload."""
    nim_col, name_col, start = 0, 1, 0
    head = [c.lower() for c in rows[0]] if rows else []
    if "nim" in head:
        nim_col = head.index("nim")
        name_col = next(
            (i for i, c in enumerate(head) if c.startswith(("nama", "name"))), None
        )
        if name_col is None:
            return {}, ["Kolom Nama tidak ditemukan di baris judul"]
        start = 1
    entries, errors = {}, []
    width = max(nim_col, name_col) + 1
    for line, row in enumerate(rows[start:], start + 1):
        cells = list(row) + [""] * width
        nim, name = cells[nim_col], sanitize_input(cells[name_col])
        if not nim and not name:
            continue
        if not valid_nim(nim):
            errors.append(
                f"Baris {line}: NIM {nim or '(kosong)'} tidak valid "
                "(harus 8 digit, diawali 133)"
            )
        elif not name or len(name) > 200:
            errors.append(f"Baris {line}: nama NIM {nim} kosong atau terlalu panjang")
        elif nim in entries:
            errors.append(f"Baris {line}: NIM {nim} muncul dua kali")
        else:
            entries[nim] = name
    return entries, errors


def save(entries: dict):
    """Insert new NIMs and rename changed ones. Returns (added, renamed)."""
    # All rows, not IN (...): SQLite 3.22 on the Jetson caps parameters at 999.
    existing = {r.nim: r for r in RosterStudent.query.all()}
    added = renamed = 0
    for nim, name in entries.items():
        row = existing.get(nim)
        if row is None:
            db.session.add(RosterStudent(nim=nim, name=name))
            added += 1
        elif row.name != name:
            row.name = name
            renamed += 1
    db.session.commit()
    return added, renamed


def name_for(nim: str):
    row = db.session.get(RosterStudent, nim)
    return row.name if row else None


def stats() -> dict:
    """Roster size, how many of its NIMs have an (undeleted) account, last change."""
    total = RosterStudent.query.count()
    registered = (
        db.session.query(func.count(RosterStudent.nim))
        .join(Student, Student.nim == RosterStudent.nim)
        .outerjoin(DeletedStudent, DeletedStudent.student_id == Student.id)
        .filter(DeletedStudent.student_id.is_(None))
        .scalar()
    )
    # shortcut: "last upload" is the newest added/renamed row, so an upload
    # that changes nothing keeps the old time; store upload times if that matters.
    updated = db.session.query(func.max(RosterStudent.updated_at)).scalar()
    return {
        "total": total,
        "registered": registered,
        "unregistered": total - registered,
        "updated_at": updated,
    }
