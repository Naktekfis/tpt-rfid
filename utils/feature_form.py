"""Formulir Critical Feature (penilaian by dosen/penilai): the questions, once.

The template renders from SECTIONS and the server validates against QUESTIONS.
Text is the approved form, typos included.
"""

from __future__ import annotations

import json
from typing import Dict, List, Optional, Tuple

TITLE = 'Formulir Critical Feature'
LEAD = 'Berikut ini adalah formulir untuk list fitur kritis yang diperlukan, adapun fitur kritis tersebut:'
OVERVIEW = ['Registrasi peserta menggunakan KTM',
 'Pengujian Pengambilan Alat Dengan Izin',
 'Pengujian Pengambilan Alat Tanpa Izin',
 'Pengujian Pengambilan Alat Tanpa Verfikasi',
 'Pengujian Pengiriman Email',
 'Pengujian Admin',
 '[Final] Pengujian Pengambilan Alat']

# (id, type, label, help); type: yt = Ya/Tidak, r6 = scale 1-6, text, par.
IDENTITY = [
    (1, 'text', 'Nama', 'Contoh: Ahmad Farhan'),
    (2, 'text', 'NIP', 'Contoh: 13323018'),
]

SECTIONS = [
    {
        "title": '1. Registrasi peserta menggunakan KTM',
        "note": None,
        "intro": 'Adapun list fitur pada bagian ini:',
        "items": ['i. Data diri', 'ii. Foto wajah', 'iii. Deteksi KTM'],
        "questions": [
            (3, 'yt', 'Apakah bagian fitur "Data Diri" berjalan?', 'Data diri terdiri dari: Nama lengkap, NIM, No. HP, dan Email.'),
            (4, 'yt', 'Apakah bagian fitur "Foto Wajah" berjalan?', None),
            (5, 'yt', 'Apakah bagian fitur "Deteksi KTM" berjalan?', None),
            (6, 'r6', 'Rating bagian fitur "Registrasi Peserta Menggunakan KTM" secara keseluruhan', None),
        ],
    },
    {
        "title": '2. Pengujian Pengambilan Alat Dengan Izin',
        "note": None,
        "intro": 'Adapun list fitur pada bagian ini:',
        "items": ['i. Deteksi KTM', 'ii. Pembacaan RFID', 'iii. Pembacaan Sistem'],
        "questions": [
            (7, 'yt', 'Apakah bagian fitur "Deteksi KTM" berjalan?', 'Deteksi KTM dinyatakan berhasil apabila masuk pada tampilan peminjaman'),
            (8, 'yt', 'Apakah bagian fitur "Pembacaan RFID" berjalan?', 'Pembacaan RFID dinyatakan berhasil apabila status peminjaman berubah dari "di rak" menjadi "dipinjam"'),
            (9, 'yt', 'Apakah bagian fitur "Pembacaan Sistem" berjalan?', 'Pembacaan sistem dinyatakan berhasil apabila status peminjaman berubah dari "di rak" menjadi "dipinjam" dan berhasil disimpan'),
            (10, 'r6', 'Rating bagian fitur "Pengujian Pengambilan Alat Dengan Izin" secara keseluruhan', None),
        ],
    },
    {
        "title": '3. Pengujian Pengambilan Alat Tanpa Izin',
        "note": None,
        "intro": 'Adapun list fitur pada bagian ini:',
        "items": ['i. Alarm', 'ii. Pembacaan RFID', 'iii. Pembacaan Sistem'],
        "questions": [
            (11, 'yt', 'Apakah bagian fitur "Alarm" berjalan?', 'Alarm dinyatakan berhasil apabila bisa mendeteksi barang hilang ketika tidak menempelkan KTM'),
            (12, 'yt', 'Apakah bagian fitur "Pembacaan RFID" berjalan?', 'RFID membaca status peminjaman dinyatakan berhasil apabila status peminjaman berubah dari "di rak" menjadi "hilang"'),
            (13, 'yt', 'Apakah bagian fitur "Pembacaan Sistem" berjalan?', 'Pembacaan sistem dinyatakan berhasil apabila status peminjaman berubah dari "di rak" menjadi "hilang" dan berhasil disimpan'),
            (14, 'r6', 'Rating bagian fitur "Pengujian Pengambilan Alat Tanpa Izin" secara keseluruhan', None),
        ],
    },
    {
        "title": '4. Pengujian Pengambilan Alat Tanpa Verfikasi',
        "note": None,
        "intro": 'Adapun list fitur pada bagian ini:',
        "items": ['i. Pemberitahuan', 'ii. Pembacaan RFID', 'iii. Pembacaan Sistem'],
        "questions": [
            (15, 'yt', 'Apakah bagian fitur "Pemberitahuan" berjalan?', 'Pemberitahuan dinyatakan berhasil apabila bisa mendeteksi barang dikembalikan ketika tidak menempelkan KTM, dapat dilihat pada tulisan "dikembalikan, belum diverfikasi admin"'),
            (16, 'yt', 'Apakah bagian fitur "Pembacaan RFID" berjalan?', 'RFID membaca status peminjaman dinyatakan berhasil apabila status peminjaman berubah dari "di rak" menjadi "dikembalikan, belum diverifikasi admin"'),
            (17, 'yt', 'Apakah bagian fitur "Pembacaan Sistem" berjalan?', 'Pembacaan sistem dinyatakan berhasil apabila status peminjaman berubah dari "di rak" menjadi  "dikembalikan, belum diverifikasi admin" dan berhasil disimpan'),
            (18, 'r6', 'Rating bagian fitur "Pengujian Pengambilan Alat Tanpa Verfikasi" secara keseluruhan', None),
        ],
    },
    {
        "title": '5. Pengujian Pengiriman Email',
        "note": 'Email yang diuji adalah email peringatan peminjaman (pengingat batas waktu pengembalian).',
        "intro": 'Adapun list fitur pada bagian ini:',
        "items": ['i. List peserta peminjam', 'ii. Email berhasil terkirim', 'iii. Peminjam mendapatkan email'],
        "questions": [
            (19, 'yt', 'Apakah bagian fitur "List peserta peminjam" berjalan?', 'List Peserta Peminjam dinyatakan berhasil apabila terlihat list peserta pada tampilan layar'),
            (20, 'yt', 'Apakah bagian fitur "Email berhasil terkirim" berjalan?', 'Email peringatan berhasil terkirim dinyatakan berhasil apabila terlihat notifikasi "email berhasil terkirim"'),
            (21, 'yt', 'Apakah bagian fitur "Peminjaman mendapatkan email" berjalan?', 'Peminjaman mendapatkan email berhasil terkirim dinyatakan berhasil apabila terlihat email peringatan peminjaman di kotak masuk email peserta'),
            (22, 'r6', 'Rating bagian fitur "Pengujian Pengiriman Email" secara keseluruhan', None),
        ],
    },
    {
        "title": '6. Pengujian Admin',
        "note": None,
        "intro": 'Adapun list fitur pada bagian ini:',
        "items": ['i. Monitor Alat', 'ii. Monitor Mahasiswa', 'iii. Keamanan', 'iv. Tambah Alat', 'v. Riwayat Peminjaman'],
        "questions": [
            (23, 'yt', 'Apakah bagian fitur "Monitor Alat" berjalan?', 'Monitor Alat dinyatakan berhasil apabila terlihat list informasi alarm, pengembalian tanpa verifkasi, database alat'),
            (24, 'yt', 'Apakah bagian fitur "Monitor Mahasiswa" berjalan?', 'Monitor Mahasiswa dinyatakan berhasil apabila terlihat list mahasiswa peminjam, beserta kelola untuk pengiriman email'),
            (25, 'yt', 'Apakah bagian fitur "Keamanan" berjalan?', 'Keaman dinyatakan berhasil apabila terlihat list historis kejadian terbaru, wajah admin untuk registrasi, beserta list admin'),
            (26, 'yt', 'Apakah bagian fitur "Tambah Alat" berjalan?', 'Tambah Alat dinyatakan berhasil apabila berhasil melakukan registrasi alat, dimulai dari jenis, nomor unit, tag RFID, dan foto jenis alat.'),
            (27, 'yt', 'Apakah bagian fitur "Riwayat Peminjaman" berjalan?', 'Riwayat Peminjaman dinyatakan berhasil apabila berhasil karena terdapat list riwayat peminjaman dan dapat di download dalam beberapa bentuk'),
            (28, 'r6', 'Rating bagian fitur "Pengujian Admin" secara keseluruhan', None),
        ],
    },
    {
        "title": '7. [Final] Pengujian Pengambilan Alat',
        "note": None,
        "intro": 'Adapun list fitur pada bagian ini:',
        "items": ['i. Deteksi KTM', 'ii. Pembacaan RFID', 'iii. Pembacaan Sistem'],
        "questions": [
            (29, 'yt', 'Apakah bagian fitur "Deteksi KTM" berjalan?', 'Deteksi KTM dinyatakan berhasil apabila masuk pada tampilan peminjaman'),
            (30, 'yt', 'Apakah bagian fitur "Pembacaan RFID" berjalan?', 'Pembacaan RFID dinyatakan berhasil apabila status peminjaman berubah dari "di rak" menjadi "dipinjam"'),
            (31, 'yt', 'Apakah bagian fitur "Pembacaan Sistem" berjalan?', 'Pembacaan sistem dinyatakan berhasil apabila status peminjaman berubah dari "di rak" menjadi "dipinjam" dan berhasil disimpan'),
            (32, 'r6', 'Rating bagian fitur "[Final] Pengujian Pengambilan Alat" secara keseluruhan', None),
        ],
    },
    {
        "title": '8. Tambahan',
        "note": None,
        "intro": 'Adapun "tambahan" pada bagian ini:',
        "items": ['i. Kritik', 'ii. Saran', 'iii. Lainnya'],
        "questions": [
            (33, 'par', 'Kritik', 'Kritik dilayangkan setelah menilai seluruh fitur, sehingga dapat dijelaskan secara keseluruhan'),
            (34, 'par', 'Saran', 'Saran dilayangkan setelah menilai seluruh fitur, sehingga dapat dijelaskan secara keseluruhan'),
            (35, 'par', 'Lainnya', '"Lainnya" dilayangkan apabila ada keinginan atau request tertentu'),
        ],
    },
]

QUESTIONS = {q[0]: q for q in IDENTITY + [q for sec in SECTIONS for q in sec["questions"]]}
SHORT_MAX = 200
PAR_MAX = 4000


def validate(form) -> Tuple[Dict[int, str], List[int]]:
    """(clean answers by id, ids that are missing or invalid) from a submitted form."""
    answers: Dict[int, str] = {}
    bad: List[int] = []
    for qid, kind, _label, _help in QUESTIONS.values():
        raw = (form.get("q%d" % qid) or "").strip()
        limit = PAR_MAX if kind == "par" else SHORT_MAX
        ok = {
            "yt": raw in ("Ya", "Tidak"),
            "r6": raw in ("1", "2", "3", "4", "5", "6"),
        }.get(kind, bool(raw) and len(raw) <= limit)
        if ok:
            answers[qid] = raw
        else:
            bad.append(qid)
            if raw:
                answers[qid] = raw[:limit]
    return answers, bad


def encode(answers: Dict[int, str]) -> str:
    return json.dumps({str(k): v for k, v in answers.items()}, ensure_ascii=False)


def csv_header() -> List[str]:
    """created_at, nama, nip, then Q3.. with the section it belongs to."""
    head = ["created_at (WIB)", "nama", "nip"]
    for sec in SECTIONS:
        for qid, _kind, label, _help in sec["questions"]:
            head.append("Q%d %s: %s" % (qid, sec["title"], label))
    return head


def csv_row(created_wib, nama: str, nip: str, raw: Optional[str]) -> List[str]:
    data = json.loads(raw or "{}")
    row = [created_wib.strftime("%Y-%m-%d %H:%M:%S") if created_wib else "", nama, nip]
    for sec in SECTIONS:
        row += [data.get(str(qid), "") for qid, *_ in sec["questions"]]
    return row
