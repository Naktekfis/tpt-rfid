"""Non-student borrowers (Dosen / Tendik / Lain-lain): form validation for
/admin/register/non. Stored as a Student with an "NM…" id plus a BorrowerProfile."""

from __future__ import annotations

import re

from .helpers import sanitize_input

CATEGORIES = ("Dosen", "Tendik", "Lain-lain")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def parse_non_student(form):
    """(data, None) with name/email/category/unit, or (None, error message)."""
    category = form.get("category", "")
    name = sanitize_input(form.get("name", "")).strip()
    email = form.get("email", "").strip()
    unit = sanitize_input(form.get("unit", "")).strip()
    if category not in CATEGORIES:
        return None, "Pilih kategori: Dosen, Tendik, atau Lain-lain"
    if not name or len(name) > 200:
        return None, "Nama lengkap harus diisi, maksimal 200 karakter"
    if len(email) > 200 or not _EMAIL.match(email):
        return None, "Email tidak valid"
    if len(unit) > 200:
        return None, "Unit atau instansi maksimal 200 karakter"
    return {"name": name, "email": email, "category": category, "unit": unit}, None
