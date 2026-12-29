"""Questions, validation and versioned CSV export for Formulir Penilaian K-102."""

from __future__ import annotations

import json
from typing import Dict, List, Optional, Tuple

TITLE = "Formulir Penilaian K-102"
LEAD = (
    "Formulir ini menilai tujuh fitur wajib (MUST have) Orbit, sistem peminjaman alat "
    "berbasis RFID di Lab Fabrikasi Teknik Fisika ITB. Setiap bagian berisi pertanyaan "
    "Ya/Tidak untuk setiap bagian fitur dan satu nilai keseluruhan 1 sampai 6. "
    "Ketujuh fitur tersebut:"
)
VERSION = 2
CHOICES = {
    "yt": ("Ya", "Tidak"),
    "r6": ("1", "2", "3", "4", "5", "6"),
    "role": ("Klien", "Pengawas", "Umum", "Lainnya"),
}
OPTIONAL = frozenset(range(35, 42))

IDENTITY = [
    (1, "text", "Nama", "Nama lengkap beserta gelar."),
    (
        2,
        "text",
        "NIM/NIP/Nopeg",
        "NIP atau Nopeg untuk dosen dan tenaga kependidikan, NIM untuk mahasiswa.",
    ),
    (3, "role", "Peran penilai", "Pilih peran Anda dalam penilaian."),
]

SECTIONS = [
    {
        "title": "1. Pendaftaran Peminjam dengan KTM",
        "note": "Pendaftaran dilakukan oleh admin di station. Mahasiswa didaftarkan dengan NIM yang ada di Daftar "
        "NIM lab.",
        "intro": "Bagian fitur yang dinilai:",
        "items": ["Data Peminjam", "Foto Wajah", "Pendaftaran KTM"],
        "questions": [
            (
                4,
                "yt",
                'Apakah bagian fitur "Data Peminjam" berjalan?',
                "Berhasil apabila nama dan email ITB terisi otomatis setelah admin mengetik NIM yang ada di "
                "Daftar NIM.",
            ),
            (
                5,
                "yt",
                'Apakah bagian fitur "Foto Wajah" berjalan?',
                "Berhasil apabila foto dari kamera station tersimpan dan tampil di daftar Peminjam.",
            ),
            (
                6,
                "yt",
                'Apakah bagian fitur "Pendaftaran KTM" berjalan?',
                "Berhasil apabila KTM yang ditempelkan terbaca dan kolom Kartu di daftar Peminjam berisi "
                '"Terdaftar".',
            ),
            (
                7,
                "r6",
                "Nilai keseluruhan: Pendaftaran Peminjam dengan KTM",
                "1 = tidak berjalan, 6 = berjalan sangat baik",
            ),
        ],
    },
    {
        "title": "2. Pengujian Pengambilan Alat dengan Izin",
        "note": "Tim memperagakan peminjaman satu alat dengan KTM.",
        "intro": "Bagian fitur yang dinilai:",
        "items": ["Deteksi KTM", "Pembacaan RFID", "Pencatatan Sistem"],
        "questions": [
            (
                8,
                "yt",
                'Apakah bagian fitur "Deteksi KTM" berjalan?',
                'Berhasil apabila layar sesi terbuka dengan label "Sesi KTM", nama, dan NIM peminjam.',
            ),
            (
                9,
                "yt",
                'Apakah bagian fitur "Pembacaan RFID" berjalan?',
                'Berhasil apabila alat yang diambil dari rak muncul di daftar "Anda pinjam" beserta batas '
                "kembalinya.",
            ),
            (
                10,
                "yt",
                'Apakah bagian fitur "Pencatatan Sistem" berjalan?',
                'Berhasil apabila setelah tombol Selesai ditekan, unit berstatus "Dipinjam" atas nama '
                "peminjam di Monitor Alat dan Riwayat, dengan batas kembali 24 jam.",
            ),
            (
                11,
                "r6",
                "Nilai keseluruhan: Pengujian Pengambilan Alat dengan Izin",
                "1 = tidak berjalan, 6 = berjalan sangat baik",
            ),
        ],
    },
    {
        "title": "3. Pengujian Pengambilan Alat tanpa Izin (Fitur Unggulan)",
        "note": "Alat diambil dari rak tanpa membuka sesi.",
        "intro": "Bagian fitur yang dinilai:",
        "items": [
            "Alarm",
            "Pembacaan RFID",
            "Pencatatan Sistem dan Klip Kamera",
            "Sesi dalam 60 Detik",
        ],
        "questions": [
            (
                12,
                "yt",
                'Apakah bagian fitur "Alarm" berjalan?',
                'Berhasil apabila buzzer berbunyi dan station menampilkan "Alat diambil tanpa izin" beserta '
                "nama unit dan waktunya.",
            ),
            (
                13,
                "yt",
                'Apakah bagian fitur "Pembacaan RFID" berjalan?',
                'Berhasil apabila unit bertanda "Diambil tanpa izin" (kotak merah di Home), dan tanda itu '
                "hilang sendiri saat alat ditaruh kembali di rak.",
            ),
            (
                14,
                "yt",
                'Apakah bagian fitur "Pencatatan Sistem dan Klip Kamera" berjalan?',
                "Berhasil apabila kejadian tercatat di Ringkasan admin dan menu Keamanan, dan klip "
                "kameranya dapat diputar.",
            ),
            (
                15,
                "yt",
                'Apakah bagian fitur "Sesi dalam 60 Detik" berjalan?',
                "Berhasil apabila KTM yang ditempelkan dalam 60 detik setelah alarm mengubah kejadian itu "
                "menjadi pinjaman atas nama pemilik KTM.",
            ),
            (
                16,
                "r6",
                "Nilai keseluruhan: Pengujian Pengambilan Alat tanpa Izin (Fitur Unggulan)",
                "1 = tidak berjalan, 6 = berjalan sangat baik",
            ),
        ],
    },
    {
        "title": "4. Pengujian Pengembalian Alat",
        "note": "Alat ditaruh kembali di rak tanpa menempelkan KTM. Pengembalian tidak memerlukan sesi atau "
        "verifikasi admin.",
        "intro": "Bagian fitur yang dinilai:",
        "items": ["Pengembalian tanpa Login", "Pembacaan RFID", "Pencatatan Sistem"],
        "questions": [
            (
                17,
                "yt",
                'Apakah bagian fitur "Pengembalian tanpa Login" berjalan?',
                "Berhasil apabila alat dapat ditaruh di rak tanpa menempelkan KTM atau memindai QR, dan "
                "station tidak membunyikan alarm.",
            ),
            (
                18,
                "yt",
                'Apakah bagian fitur "Pembacaan RFID" berjalan?',
                'Berhasil apabila status unit kembali menjadi "Di rak" di Home station dalam beberapa '
                "detik.",
            ),
            (
                19,
                "yt",
                'Apakah bagian fitur "Pencatatan Sistem" berjalan?',
                'Berhasil apabila pinjaman berstatus "Dikembalikan" di Riwayat beserta waktu kembalinya.',
            ),
            (
                20,
                "r6",
                "Nilai keseluruhan: Pengujian Pengembalian Alat",
                "1 = tidak berjalan, 6 = berjalan sangat baik",
            ),
        ],
    },
    {
        "title": "5. Pengujian Pengiriman Email",
        "note": "Email yang diuji adalah email pengingat batas pengembalian. Sistem mengirimnya otomatis saat "
        "batas 24 jam tiba dan sehari setelahnya; saat pengujian, pengingat dikirim manual oleh admin.",
        "intro": "Bagian fitur yang dinilai:",
        "items": ["Daftar Peminjam", "Email Terkirim", "Peminjam Menerima Email"],
        "questions": [
            (
                21,
                "yt",
                'Apakah bagian fitur "Daftar Peminjam" berjalan?',
                "Berhasil apabila halaman Peminjam (Tampilkan: Dengan pinjaman aktif) menampilkan peminjam "
                "beserta alat dan batas kembalinya.",
            ),
            (
                22,
                "yt",
                'Apakah bagian fitur "Email Terkirim" berjalan?',
                'Berhasil apabila setelah Kelola > Kirim pengingat muncul pesan "Email pengingat terkirim." '
                'dan tabel Email pengingat di Riwayat mencatat hasil "Terkirim".',
            ),
            (
                23,
                "yt",
                'Apakah bagian fitur "Peminjam Menerima Email" berjalan?',
                "Berhasil apabila email pengingat masuk ke kotak masuk email peminjam.",
            ),
            (
                24,
                "r6",
                "Nilai keseluruhan: Pengujian Pengiriman Email",
                "1 = tidak berjalan, 6 = berjalan sangat baik",
            ),
        ],
    },
    {
        "title": "6. Pengujian Admin",
        "note": "Admin masuk lewat tombol Admin di station (wajah atau PIN), atau dari PC dan HP dengan PIN.",
        "intro": "Bagian fitur yang dinilai:",
        "items": [
            "Monitor Alat",
            "Peminjam",
            "Keamanan",
            "Tambah Alat",
            "Riwayat Peminjaman",
        ],
        "questions": [
            (
                25,
                "yt",
                'Apakah bagian fitur "Monitor Alat" berjalan?',
                "Berhasil apabila menu Alat > Alat di rak menampilkan status setiap unit, peminjam, dan "
                "batas kembali, dengan unit yang diambil tanpa izin di baris paling atas.",
            ),
            (
                26,
                "yt",
                'Apakah bagian fitur "Peminjam" berjalan?',
                "Berhasil apabila menu Peminjam menampilkan daftar mahasiswa dan non-mahasiswa, keadaan HP "
                "dan kartu, serta pinjaman aktif.",
            ),
            (
                27,
                "yt",
                'Apakah bagian fitur "Keamanan" berjalan?',
                "Berhasil apabila menu Lainnya > Keamanan menampilkan kejadian terbaru beserta klipnya, "
                "kondisi kamera, wajah admin, dan riwayat login admin.",
            ),
            (
                28,
                "yt",
                'Apakah bagian fitur "Tambah Alat" berjalan?',
                "Berhasil apabila unit baru dapat didaftarkan dari jenis, nomor unit, tag RFID, dan foto "
                "jenis, lalu muncul di Home station dan Monitor Alat.",
            ),
            (
                29,
                "yt",
                'Apakah bagian fitur "Riwayat Peminjaman" berjalan?',
                "Berhasil apabila riwayat peminjaman dapat disaring per periode dan diunduh sebagai berkas "
                "Excel atau CSV.",
            ),
            (
                30,
                "r6",
                "Nilai keseluruhan: Pengujian Admin",
                "1 = tidak berjalan, 6 = berjalan sangat baik",
            ),
        ],
    },
    {
        "title": "7. Pengujian Pengambilan Alat",
        "note": "Penilai mencoba sendiri dengan kartu uji dari tim dan mengikuti petunjuk di layar station, tanpa "
        "dibantu.",
        "intro": "Bagian fitur yang dinilai:",
        "items": ["Deteksi KTM", "Pembacaan RFID", "Pencatatan Sistem"],
        "questions": [
            (
                31,
                "yt",
                'Apakah bagian fitur "Deteksi KTM" berjalan?',
                "Berhasil apabila sesi terbuka setelah penilai menempelkan kartu uji sendiri.",
            ),
            (
                32,
                "yt",
                'Apakah bagian fitur "Pembacaan RFID" berjalan?',
                'Berhasil apabila dua alat yang diambil dalam satu sesi muncul terpisah di daftar "Anda '
                'pinjam".',
            ),
            (
                33,
                "yt",
                'Apakah bagian fitur "Pencatatan Sistem" berjalan?',
                "Berhasil apabila setelah tombol Selesai ditekan, ringkasan menampilkan kedua alat beserta "
                "batas kembalinya, lalu station kembali ke Home.",
            ),
            (
                34,
                "r6",
                "Nilai keseluruhan: Pengujian Pengambilan Alat",
                "1 = tidak berjalan, 6 = berjalan sangat baik",
            ),
        ],
    },
    {
        "title": "8. Fitur Pendukung (Opsional: SHOULD / NICE to have)",
        "note": "Kosongkan pertanyaan yang fiturnya tidak diperagakan.",
        "intro": "Bagian fitur yang dinilai:",
        "items": [
            "Pinjam dengan HP",
            "Login Admin dengan Wajah",
            "Analitik",
            "Panel Admin dari Luar Lab",
        ],
        "questions": [
            (
                35,
                "yt",
                'Apakah bagian fitur "Pinjam dengan HP" berjalan? (SHOULD)',
                "Berhasil apabila HP yang sudah terhubung dapat membuka sesi lewat QR login di station.",
            ),
            (
                36,
                "yt",
                'Apakah bagian fitur "Login Admin dengan Wajah" berjalan? (SHOULD)',
                "Berhasil apabila admin dapat masuk di station dengan wajah, dan papan PIN muncul bila "
                "wajah tidak dikenali 3 kali.",
            ),
            (
                37,
                "yt",
                'Apakah bagian fitur "Analitik" berjalan? (NICE to have)',
                "Berhasil apabila halaman Analitik menampilkan pola pemakaian alat dan peminjam, dan "
                "laporan PDF dapat diunduh.",
            ),
            (
                38,
                "yt",
                'Apakah bagian fitur "Panel Admin dari Luar Lab" berjalan? (SHOULD)',
                "Berhasil apabila panel admin dapat dibuka dari PC atau HP di luar jaringan lab.",
            ),
        ],
    },
    {
        "title": "9. Tambahan (Opsional)",
        "note": None,
        "intro": "Bagian fitur yang dinilai:",
        "items": ["Kritik", "Saran", "Lainnya"],
        "questions": [
            (
                39,
                "par",
                "Kritik",
                "Isian panjang, opsional. Kritik untuk keseluruhan fitur.",
            ),
            (
                40,
                "par",
                "Saran",
                "Isian panjang, opsional. Saran untuk keseluruhan fitur.",
            ),
            (
                41,
                "par",
                "Lainnya",
                "Isian panjang, opsional. Keinginan atau permintaan tertentu.",
            ),
        ],
    },
]

OVERVIEW = [sec["title"].split(". ", 1)[1] for sec in SECTIONS[:7]]

# Preserve the exact original question labels for submissions without a version.
LEGACY_HEADERS = [
    'Q3 1. Registrasi peserta menggunakan KTM: Apakah bagian fitur "Data Diri" berjalan?',
    'Q4 1. Registrasi peserta menggunakan KTM: Apakah bagian fitur "Foto Wajah" berjalan?',
    'Q5 1. Registrasi peserta menggunakan KTM: Apakah bagian fitur "Deteksi KTM" berjalan?',
    'Q6 1. Registrasi peserta menggunakan KTM: Rating bagian fitur "Registrasi Peserta Menggunakan KTM" secara '
    "keseluruhan",
    'Q7 2. Pengujian Pengambilan Alat Dengan Izin: Apakah bagian fitur "Deteksi KTM" berjalan?',
    'Q8 2. Pengujian Pengambilan Alat Dengan Izin: Apakah bagian fitur "Pembacaan RFID" berjalan?',
    'Q9 2. Pengujian Pengambilan Alat Dengan Izin: Apakah bagian fitur "Pembacaan Sistem" berjalan?',
    'Q10 2. Pengujian Pengambilan Alat Dengan Izin: Rating bagian fitur "Pengujian Pengambilan Alat Dengan '
    'Izin" secara keseluruhan',
    'Q11 3. Pengujian Pengambilan Alat Tanpa Izin: Apakah bagian fitur "Alarm" berjalan?',
    'Q12 3. Pengujian Pengambilan Alat Tanpa Izin: Apakah bagian fitur "Pembacaan RFID" berjalan?',
    'Q13 3. Pengujian Pengambilan Alat Tanpa Izin: Apakah bagian fitur "Pembacaan Sistem" berjalan?',
    'Q14 3. Pengujian Pengambilan Alat Tanpa Izin: Rating bagian fitur "Pengujian Pengambilan Alat Tanpa Izin" '
    "secara keseluruhan",
    'Q15 4. Pengujian Pengambilan Alat Tanpa Verfikasi: Apakah bagian fitur "Pemberitahuan" berjalan?',
    'Q16 4. Pengujian Pengambilan Alat Tanpa Verfikasi: Apakah bagian fitur "Pembacaan RFID" berjalan?',
    'Q17 4. Pengujian Pengambilan Alat Tanpa Verfikasi: Apakah bagian fitur "Pembacaan Sistem" berjalan?',
    'Q18 4. Pengujian Pengambilan Alat Tanpa Verfikasi: Rating bagian fitur "Pengujian Pengambilan Alat Tanpa '
    'Verfikasi" secara keseluruhan',
    'Q19 5. Pengujian Pengiriman Email: Apakah bagian fitur "List peserta peminjam" berjalan?',
    'Q20 5. Pengujian Pengiriman Email: Apakah bagian fitur "Email berhasil terkirim" berjalan?',
    'Q21 5. Pengujian Pengiriman Email: Apakah bagian fitur "Peminjaman mendapatkan email" berjalan?',
    'Q22 5. Pengujian Pengiriman Email: Rating bagian fitur "Pengujian Pengiriman Email" secara keseluruhan',
    'Q23 6. Pengujian Admin: Apakah bagian fitur "Monitor Alat" berjalan?',
    'Q24 6. Pengujian Admin: Apakah bagian fitur "Monitor Mahasiswa" berjalan?',
    'Q25 6. Pengujian Admin: Apakah bagian fitur "Keamanan" berjalan?',
    'Q26 6. Pengujian Admin: Apakah bagian fitur "Tambah Alat" berjalan?',
    'Q27 6. Pengujian Admin: Apakah bagian fitur "Riwayat Peminjaman" berjalan?',
    'Q28 6. Pengujian Admin: Rating bagian fitur "Pengujian Admin" secara keseluruhan',
    'Q29 7. [Final] Pengujian Pengambilan Alat: Apakah bagian fitur "Deteksi KTM" berjalan?',
    'Q30 7. [Final] Pengujian Pengambilan Alat: Apakah bagian fitur "Pembacaan RFID" berjalan?',
    'Q31 7. [Final] Pengujian Pengambilan Alat: Apakah bagian fitur "Pembacaan Sistem" berjalan?',
    'Q32 7. [Final] Pengujian Pengambilan Alat: Rating bagian fitur "[Final] Pengujian Pengambilan Alat" secara '
    "keseluruhan",
    "Q33 8. Tambahan: Kritik",
    "Q34 8. Tambahan: Saran",
    "Q35 8. Tambahan: Lainnya",
]

QUESTIONS = {
    q[0]: q for q in IDENTITY + [q for sec in SECTIONS for q in sec["questions"]]
}
SHORT_MAX = 200
PAR_MAX = 4000


def validate(form) -> Tuple[Dict[int, str], List[int]]:
    """Return cleaned answers and missing or invalid question IDs."""
    answers: Dict[int, str] = {}
    bad: List[int] = []
    for qid, kind, _label, _help in QUESTIONS.values():
        raw = (form.get("q%d" % qid) or "").strip()
        if not raw and qid in OPTIONAL:
            continue
        limit = PAR_MAX if kind == "par" else SHORT_MAX
        ok = (
            raw in CHOICES[kind] if kind in CHOICES else bool(raw) and len(raw) <= limit
        )
        if not ok:
            bad.append(qid)
        if raw:
            answers[qid] = raw[:limit]
    return answers, bad


def encode(answers: Dict[int, str]) -> str:
    data = {str(k): v for k, v in answers.items()}
    data["_version"] = VERSION
    return json.dumps(data, ensure_ascii=False)


def is_legacy(raw: Optional[str]) -> bool:
    return json.loads(raw or "{}").get("_version") != VERSION


def csv_header(include_legacy: bool = False) -> List[str]:
    head = [
        "created_at (WIB)",
        "nama",
        "nim_nip_nopeg",
        "peran penilai",
        "versi formulir",
    ]
    for sec in SECTIONS:
        for qid, _kind, label, _help in sec["questions"]:
            head.append("Q%d %s: %s" % (qid, sec["title"], label))
    if include_legacy:
        head += ["Formulir lama: " + label for label in LEGACY_HEADERS]
    return head


def csv_safe(value: str) -> str:
    """Quote a cell that a spreadsheet would run as a formula."""
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def csv_row(
    created_wib, nama: str, nip: str, raw: Optional[str], include_legacy: bool = False
) -> List[str]:
    data = json.loads(raw or "{}")
    legacy = data.get("_version") != VERSION
    row = [
        created_wib.strftime("%Y-%m-%d %H:%M:%S") if created_wib else "",
        nama,
        nip,
        "" if legacy else data.get("3", ""),
        "1" if legacy else str(VERSION),
    ]
    for sec in SECTIONS:
        row += [
            "" if legacy else data.get(str(qid), "") for qid, *_ in sec["questions"]
        ]
    if include_legacy:
        row += [data.get(str(qid), "") if legacy else "" for qid in range(3, 36)]
    return [csv_safe(cell) for cell in row]
