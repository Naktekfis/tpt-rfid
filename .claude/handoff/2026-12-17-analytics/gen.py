"""Analitik mockup: local previews (site/*.html) and canvas artboards (root/project/*.dc.html)."""

import os
import shutil

S = os.path.dirname(os.path.abspath(__file__))
REPO = "/home/ahmad/tpt-rfid/static/css/"
FONTS = {
    "Poppins-Light.woff2": "/_blob/1a266d2a425c2c99d956c3a8b370239f",
    "Poppins-Regular.woff2": "/_blob/7c062e9f1b060ea50fd17e92517fc2b1",
    "Poppins-SemiBold.woff2": "/_blob/4c11ad784cf94325d4b8221fed5ab1ee",
    "Poppins-Bold.woff2": "/_blob/ec23770e03afccbc1b0eaa7593542681",
}
ORBIT_BLOB = "/_blob/c6e4bc050166c4f04f671e2320eabdaa"
_cb = os.path.join(S, "css_blob.txt")
CSS_BLOB = open(_cb).read().strip() if os.path.exists(_cb) else ""
NB = "\u00a0"


def dur(h, m):
    return f"{h}{NB}j{NB}{m:02d}{NB}m"


def bundle():
    parts = []
    for f in ["tokens.css", "ui.css", "pages.css", "phone-native.css"]:
        t = open(REPO + f).read()
        if f == "tokens.css":
            for k, v in FONTS.items():
                t = t.replace("../fonts/" + k, v)
        if f == "phone-native.css":
            t = t.replace("html[data-variant] ", "html ")
        parts.append(t)
    parts.append(open(os.path.join(S, "an.css")).read())
    open(os.path.join(S, "bundle.css"), "w").write("\n".join(parts))


# ---------------- data (sample; tool types and the 91-NIM roster size are from the Jetson) ----------------
TYPES = [  # name, units, loans, usage %, empty-rack count, avg duration, late
    ("Solder", 1, 31, 78, 9, dur(4, 10), 3),
    ("Multimeter", 2, 34, 52, 4, dur(3, 5), 1),
    ("Obeng", 1, 18, 40, 6, dur(1, 45), 2),
    ("Tang clipper", 2, 22, 31, 1, dur(2, 20), 0),
    ("Tang potong", 1, 14, 27, 2, dur(2, 50), 1),
    ("Tang skun", 1, 7, 9, 0, dur(1, 30), 0),
]
HEAT = {
    "Sen": [0, 1, 2, 3, 2, 1, 2, 3, 2, 1, 0],
    "Sel": [0, 1, 2, 2, 1, 1, 3, 4, 4, 2, 1],
    "Rab": [0, 1, 3, 3, 2, 0, 2, 2, 1, 1, 0],
    "Kam": [1, 1, 2, 2, 1, 1, 3, 3, 2, 1, 0],
    "Jum": [0, 2, 3, 2, 0, 0, 1, 2, 1, 0, 0],
}
WEEKS = [
    ("21 Okt", 18),
    ("28 Okt", 22),
    ("4 Nov", 25),
    ("11 Nov", 19),
    ("18 Nov", 28),
    ("25 Nov", 31),
    ("2 Des", 35),
    ("9 Des", 32),
]
TOP_UNITS = [
    ("Solder #1", 31),
    ("Multimeter #1", 20),
    ("Obeng #1", 18),
    ("Multimeter #2", 14),
    ("Tang potong #1", 14),
]
RARE_UNITS = [
    ("Tang skun #1", 7, "terakhir 2 Des"),
    ("Tang clipper #2", 3, "terakhir 28 Nov"),
]
ALARMS = [  # unit, alarms, outside a session, last
    ("Tang potong #1", 4, 3, "14 Des 2026, 15.20"),
    ("Multimeter #2", 2, 1, "11 Des 2026, 09.05"),
    ("Obeng #1", 1, 0, "9 Des 2026, 13.48"),
]
ACTIVE = [
    ("Dimas Pratama", "13323110", 14),
    ("Nadia Putri", "13324058", 11),
    ("Rizky Ananda", "13323041", 9),
    ("Siti Rahmawati", "13322007", 8),
    ("Bagas Wicaksono", "13325012", 7),
]
LATE = [
    ("Rizky Ananda", "13323041", 3, 9),
    ("Fajar Nugroho", "13324066", 2, 4),
    ("Putri Maharani", "13324017", 2, 6),
]
GEN = [
    ("2025", 6, 28),
    ("2024", 14, 25),
    ("2023", 12, 22),
    ("2022", 6, 16),
]  # NIM 133YYxxx -> 20YY
NEW = [  # first loan ever falls in the period
    ("Intan Lestari", "13325031", "Solder #1", "12 Des"),
    ("Yoga Saputra", "13325047", "Multimeter #1", "9 Des"),
    ("Bagas Wicaksono", "13325012", "Obeng #1", "2 Des"),
    ("Rani Kusuma", "13324088", "Tang clipper #1", "25 Nov"),
]
LONGEST = [  # name, NIM, unit, duration
    ("Rizky Ananda", "13323041", "Solder #1", f"1{NB}hari{NB}3{NB}j"),
    ("Fajar Nugroho", "13324066", "Multimeter #2", f"22{NB}j{NB}10{NB}m"),
    ("Putri Maharani", "13324017", "Obeng #1", f"19{NB}j{NB}40{NB}m"),
]


def angkatan(nim):
    return "20" + nim[3:5]


def pct(a, b):
    return round(a / b * 100)


def bar(p, warn=False, cls="abar"):
    return f'<span class="{cls}{" " + cls + "--warn" if warn else ""}"><span style="width: {p}%"></span></span>'


# ---------------- chrome ----------------
ICONS = [
    ("Ringkasan", "M3 11l9-8 9 8M5 9.5V21h5v-6h4v6h5V9.5", ""),
    ("Alat", "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", ""),
    (
        "Mahasiswa",
        "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8",
        "",
    ),
    ("Lainnya", "M5 12h.01M12 12h.01M19 12h.01", ' stroke-width="3.5"'),
]


def header(variant, orbit):
    if variant == "hp":
        cur = ' aria-current="page"'
        tabs = "".join(
            '<li><a href="#"'
            + (cur if n == "Lainnya" else "")
            + f'><svg class="tab__icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="{d}"{x}></path></svg><span>{n}</span></a></li>'
            for n, d, x in ICONS
        )
        return (
            f'<header class="topbar topbar--admin ptop"><span class="ptop__left"><img class="orbit" src="{orbit}" alt="Orbit" width="246" height="73"></span>'
            '<span class="ptop__title">Analitik</span><span class="ptop__right"></span></header>'
            f'<nav class="site-nav" aria-label="Menu admin"><ul>{tabs}</ul></nav>'
        )
    nav = "".join(
        f'<details class="knav__item{" is-current" if g == "Lainnya" else ""}"><summary>{g}</summary><div class="knav__panel"></div></details>'
        for g in ("Alat", "Mahasiswa", "Lainnya")
    )
    return (
        f'<header class="topbar topbar--admin topbar--kiosk"><a class="topbar__brand kbrand" href="#"><img class="orbit" src="{orbit}" alt="Orbit" width="246" height="73"></a>'
        f'<nav class="knav" aria-label="Menu admin">{nav}</nav><span class="topbar__clock num">10.42</span>'
        '<a class="btn btn--danger topbar__exit" href="#">Keluar</a></header>'
    )


def tabs(tab, prefix):
    a = f'<a href="{prefix}AnalitikAlat.dc.html" role="tab" aria-selected="{str(tab == "alat").lower()}">Alat</a>'
    p = f'<a href="{prefix}AnalitikPeminjam.dc.html" role="tab" aria-selected="{str(tab == "peminjam").lower()}">Peminjam</a>'
    return f'<div class="atabs" role="tablist" aria-label="Sudut pandang">{a}{p}</div>'


def sec(id_, title, meta, body, cls="section", head_cls=""):
    m = f'<span class="section-head__meta">{meta}</span>' if meta else ""
    return f'<section class="{cls}" aria-labelledby="{id_}"><div class="section-head{head_cls}"><h2 id="{id_}">{title}</h2>{m}</div>{body}</section>'


def hint(t):
    return f'<p class="field__hint">{t}</p>'


def heat_grid(step=1):
    hours = "".join(
        f'<span class="heat__h num">{f"{h:02d}" if (h - 7) % step == 0 else ""}</span>'
        for h in range(7, 18)
    )
    g = "<span></span>" + hours
    for d, vals in HEAT.items():
        g += f'<span class="heat__d">{d}</span>' + "".join(
            f'<span class="heat__c l{v}" title="{d} {7 + i:02d}.00"></span>'
            for i, v in enumerate(vals)
        )
    return f'<div class="heat" role="img" aria-label="Peminjaman per hari dan jam; paling ramai Selasa 14.00 sampai 16.00">{g}</div>'


HEAT_LEGEND = '<div class="heat-legend"><span>Sepi</span><span class="heat__c"></span><span class="heat__c l1"></span><span class="heat__c l2"></span><span class="heat__c l3"></span><span class="heat__c l4"></span><span>Ramai</span></div>'


def trend(sparse=False):
    mx = max(v for _, v in WEEKS)
    last = len(WEEKS) - 1
    bars = "".join(
        f'<div class="trend__w"><b class="num">{v if (not sparse or i == last) else ""}</b><i style="height: {pct(v, mx)}%"></i></div>'
        for i, (_, v) in enumerate(WEEKS)
    )
    xs = "".join(
        f"<span>{w if (not sparse or i % 2 == 1) else ''}</span>"
        for i, (w, _) in enumerate(WEEKS)
    )
    return f'<div class="trend" role="img" aria-label="Peminjaman per minggu, naik dari 18 ke 32">{bars}</div><div class="trend-x">{xs}</div>'


# ---------------- desktop / station ----------------
def stats(items):
    out = '<div class="stats" aria-label="Ringkasan periode">'
    for num, label, delta, cls, on in items:
        d = f'<span class="stat__delta {cls}">{delta}</span>' if delta else ""
        out += f'<div class="stat{" stat--on stat--warn" if on else ""}"><span class="stat__num num">{num}</span><span class="stat__label">{label}</span>{d}</div>'
    return out + "</div>"


KPI_ALAT = [
    ("126", "Peminjaman", "↑ 18% dari periode lalu", "stat__delta--up", False),
    ("4 / 8", "Unit sedang dipinjam", "", "", False),
    ("22", "Kali habis di rak", "Solder 9 kali", "stat__delta--warn", True),
    ("7", "Alarm alat", "4 di luar sesi", "", False),
]
KPI_PEM = [
    ("38", "Peminjam aktif", "dari 91 di Daftar NIM", "", False),
    ("4", "Peminjam baru", "pertama kali pinjam", "", False),
    (
        "94%",
        "Kembali tepat waktu",
        "↑ 3 poin dari periode lalu",
        "stat__delta--up",
        False,
    ),
    (dur(3, 20), "Rata-rata lama", "per pinjam · batas 1 hari", "", False),
]
NOTES = [
    ("Solder", "habis di rak 9 kali (pemakaian 78%). Pertimbangkan menambah unit."),
    ("Tang potong #1", "memicu 4 alarm, 3 di luar sesi."),
    ("Obeng set", "belum punya unit terdaftar."),
]


def rank_li(name, sub, p, val, warn=False):
    s = f'<span class="sub">{sub}</span>' if sub else ""
    return f'<li><span><strong>{name}</strong>{s}</span>{bar(p, warn)}<span class="num">{val}</span></li>'


def d_alat():
    rows = (
        "".join(
            f'<tr><td><strong>{n}</strong><span class="sub">{u} unit</span></td><td class="num">{k} kali</td>'
            f'<td><span class="abar-cell">{bar(p, p >= 70)}<span class="num">{p}%</span></span></td>'
            f'<td class="num{" status status--warn" if e >= 9 else ""}">{e}×</td><td class="num">{lama}</td><td class="num">{t}</td></tr>'
            for n, u, k, p, e, lama, t in TYPES
        )
        + '<tr><td><strong>Obeng set</strong><span class="sub">0 unit</span></td><td class="num">-</td><td><span class="sub">Belum ada unit</span></td><td></td><td></td><td></td></tr>'
    )
    alarms = "".join(
        f'<tr><td><strong>{u}</strong></td><td class="num">{a}</td><td class="num">{o}</td><td class="num">{a - o}</td><td class="num">{last}</td></tr>'
        for u, a, o, last in ALARMS
    )
    notes = "".join(f"<li><strong>{n}</strong> {t}</li>" for n, t in NOTES)
    return (
        stats(KPI_ALAT)
        + f'<section class="anote" aria-labelledby="note-alat"><h2 id="note-alat">Perlu perhatian</h2><ul>{notes}</ul></section>'
        + sec(
            "t-jenis",
            "Pemakaian per jenis",
            "urut dari pemakaian tertinggi",
            hint(
                "Pemakaian = bagian jam buka lab (07.00–18.00) saat unit sedang di luar rak. Habis di rak = berapa kali tidak ada unit tersisa."
            )
            + '<table class="table"><thead><tr><th scope="col">Jenis</th><th scope="col">Dipinjam</th><th scope="col" style="width: 26%">Pemakaian</th><th scope="col">Habis di rak</th><th scope="col">Rata-rata lama</th><th scope="col">Telat</th></tr></thead>'
            f"<tbody>{rows}</tbody></table>",
        )
        + '<div class="agrid">'
        + sec(
            "t-heat",
            "Waktu ramai",
            "peminjaman per jam · WIB",
            heat_grid() + HEAT_LEGEND + hint("Puncak: Selasa 14.00–16.00."),
        )
        + sec("t-trend", "Tren mingguan", "8 minggu terakhir", trend())
        + '</div><div class="agrid">'
        + sec(
            "t-top",
            "Unit paling sering dipinjam",
            "kali pinjam",
            '<ol class="arank">'
            + "".join(rank_li(n, "", pct(k, 31), k) for n, k in TOP_UNITS)
            + "</ol>",
        )
        + sec(
            "t-rare",
            "Unit paling jarang dipinjam",
            "kali pinjam",
            '<ol class="arank">'
            + "".join(rank_li(n, s, pct(k, 31), k) for n, k, s in RARE_UNITS)
            + "</ol>"
            + hint(
                "Unit yang tidak pernah dipinjam dalam periode ini juga muncul di sini."
            ),
        )
        + "</div>"
        + sec(
            "t-alarm",
            "Alarm per unit",
            "ketuk baris untuk riwayat unit",
            '<table class="table"><thead><tr><th scope="col">Unit</th><th scope="col">Alarm</th><th scope="col">Di luar sesi</th><th scope="col">Saat sesi</th><th scope="col">Terakhir</th></tr></thead>'
            f"<tbody>{alarms}</tbody></table>",
            head_cls=" section-head--danger",
        )
    )


def d_peminjam():
    gen_rows = "".join(
        f'<tr><td><strong>{y}</strong></td><td><span class="abar-cell">{bar(pct(a, t))}<span class="num">{pct(a, t)}%</span></span></td><td class="num">{a} dari {t}</td></tr>'
        for y, a, t in GEN
    )
    new_rows = "".join(
        f'<tr><td><strong>{n}</strong><span class="sub num">{nim}</span></td><td class="num">{angkatan(nim)}</td><td>{u}</td><td class="num">{d}</td></tr>'
        for n, nim, u, d in NEW
    )
    return (
        stats(KPI_PEM)
        + '<div class="agrid">'
        + sec(
            "p-top",
            "Peminjam teraktif",
            "kali pinjam",
            '<ol class="arank">'
            + "".join(rank_li(n, nim, pct(k, 14), k) for n, nim, k in ACTIVE)
            + "</ol>",
        )
        + sec(
            "p-late",
            "Paling sering terlambat",
            "telat dari total pinjam",
            '<ol class="arank">'
            + "".join(
                rank_li(n, nim, pct(a, b), f"{a} dari {b}", True)
                for n, nim, a, b in LATE
            )
            + "</ol>"
            + hint("Hanya terlihat di Mode Admin."),
        )
        + '</div><div class="agrid">'
        + sec(
            "p-gen",
            "Keaktifan per angkatan",
            "dari Daftar NIM",
            '<table class="table"><thead><tr><th scope="col">Angkatan</th><th scope="col" style="width: 50%">Pernah pinjam</th><th scope="col">Mahasiswa</th></tr></thead>'
            f"<tbody>{gen_rows}</tbody></table>"
            + hint("Angkatan dibaca dari NIM: 133<strong>23</strong>018 → 2023."),
        )
        + sec(
            "p-long",
            "Peminjaman terlama",
            "batas 1 hari",
            '<ol class="arank arank--plain">'
            + "".join(
                f'<li><span><strong>{n}</strong><span class="sub">{u}</span></span><span class="num">{d}</span></li>'
                for n, nim, u, d in LONGEST
            )
            + "</ol>",
        )
        + "</div>"
        + sec(
            "p-new",
            "Peminjam baru",
            "pertama kali pinjam di periode ini",
            '<table class="table"><thead><tr><th scope="col">Mahasiswa</th><th scope="col">Angkatan</th><th scope="col">Alat pertama</th><th scope="col">Tanggal</th></tr></thead>'
            f"<tbody>{new_rows}</tbody></table>",
        )
    )


def desktop_page(variant, tab, orbit, prefix):
    body = d_alat() if tab == "alat" else d_peminjam()
    return (
        f'<div class="app{" on-kiosk" if variant == "kiosk" else ""}">{header(variant, orbit)}<main class="app-main"><div class="page page--admin">'
        '<a class="pback no-phone" href="#"><span aria-hidden="true">‹</span> Kembali</a>'
        '<div class="page-head"><div><h1>Analitik</h1><p>Pola pemakaian alat dan kebiasaan peminjam. Semua waktu WIB.</p></div></div>'
        '<form class="toolbar history-filter" novalidate>'
        '<div class="field"><label class="field__label" for="an-start">Dari</label><input class="input input--sm" id="an-start" type="date" value="2026-11-16"></div>'
        '<div class="field"><label class="field__label" for="an-end">Sampai</label><input class="input input--sm" id="an-end" type="date" value="2026-12-15"></div>'
        '<button type="submit" class="btn btn--secondary btn--sm">Terapkan</button>'
        '<div class="quick-ranges" role="group" aria-label="Periode cepat"><button type="button" class="linkbtn">7 hari</button><button type="button" class="linkbtn" aria-pressed="true">30 hari</button><button type="button" class="linkbtn">Semester</button><button type="button" class="linkbtn">Semua</button></div>'
        '<span class="section-head__meta history-count num">16 Nov – 15 Des 2026</span></form>'
        f"{tabs(tab, prefix)}{body}"
        '<section class="areport" aria-labelledby="an-report"><div><h2 id="an-report">Laporan</h2><p>PDF berisi ringkasan, tab Alat dan tab Peminjam untuk 16 Nov – 15 Des 2026.</p></div>'
        '<button type="button" class="btn btn--primary">Unduh laporan PDF</button></section>'
        "</div></main></div>"
    )


# ---------------- phone ----------------
def m_kpis(items):
    out = '<div class="m-kpis" aria-label="Ringkasan periode">'
    for num, label, delta, cls, on in items:
        c = {
            "stat__delta--up": " m-kpi__d--up",
            "stat__delta--warn": " m-kpi__d--warn",
        }.get(cls, "")
        d = f'<span class="m-kpi__d{c}">{delta}</span>' if delta else ""
        out += f'<div class="m-kpi"><span class="m-kpi__n num{" m-kpi__n--warn" if on else ""}">{num}</span><span class="m-kpi__l">{label}</span>{d}</div>'
    return out + "</div>"


def m_sec(id_, title, meta, body):
    m = f'<span class="m-h__meta">{meta}</span>' if meta else ""
    return f'<section class="m-sec" aria-labelledby="{id_}"><div class="m-h"><h2 id="{id_}">{title}</h2>{m}</div>{body}</section>'


def m_row(name, meta, val, p=None, warn=False, val_sub=""):
    b = bar(p, warn, "m-bar") if p is not None else ""
    vs = f'<span class="m-row__vs">{val_sub}</span>' if val_sub else ""
    mt = f'<span class="m-row__meta">{meta}</span>' if meta else ""
    return f'<li class="m-row"><span class="m-row__main"><span class="m-row__name">{name}</span>{mt}</span><span class="m-row__val num">{val}{vs}</span>{b}</li>'


def m_list(rows):
    return f'<ul class="m-list">{"".join(rows)}</ul>'


def m_foot(t):
    return f'<p class="m-foot">{t}</p>'


def m_alat():
    notes = "".join(
        f'<li><span class="m-note__dot" aria-hidden="true"></span><span><strong>{n}</strong> {t}</span></li>'
        for n, t in NOTES
    )
    types = [
        m_row(
            n,
            f"{u} unit · {k} kali · habis {e}× · telat {t}",
            f"{p}%",
            p,
            p >= 70,
            lama,
        )
        for n, u, k, p, e, lama, t in TYPES
    ]
    types.append(m_row("Obeng set", "Belum ada unit", "–"))
    return (
        m_kpis(KPI_ALAT)
        + f'<section class="m-sec m-note" aria-labelledby="m-note"><h2 id="m-note" class="m-note__h">Perlu perhatian</h2><ul>{notes}</ul></section>'
        + m_sec(
            "m-jenis",
            "Pemakaian per jenis",
            "jam di luar rak",
            m_list(types)
            + m_foot(
                "Pemakaian = bagian jam buka lab (07.00–18.00) saat unit di luar rak. Angka kecil di kanan = rata-rata lama pinjam."
            ),
        )
        + m_sec(
            "m-heat",
            "Waktu ramai",
            "WIB",
            heat_grid(2) + HEAT_LEGEND + m_foot("Puncak: Selasa 14.00–16.00."),
        )
        + m_sec("m-trend", "Tren mingguan", "8 minggu", trend(True))
        + m_sec(
            "m-top",
            "Paling sering dipinjam",
            "kali",
            m_list([m_row(n, "", k, pct(k, 31)) for n, k in TOP_UNITS]),
        )
        + m_sec(
            "m-rare",
            "Paling jarang dipinjam",
            "kali",
            m_list([m_row(n, s, k, pct(k, 31)) for n, k, s in RARE_UNITS]),
        )
        + m_sec(
            "m-alarm",
            "Alarm per unit",
            "",
            m_list(
                [
                    m_row(u, f"{o} di luar sesi · terakhir {last.split(' 2026')[0]}", a)
                    for u, a, o, last in ALARMS
                ]
            ),
        )
    )


def m_peminjam():
    return (
        m_kpis(KPI_PEM)
        + m_sec(
            "m-top",
            "Peminjam teraktif",
            "kali",
            m_list([m_row(n, nim, k, pct(k, 14)) for n, nim, k in ACTIVE]),
        )
        + m_sec(
            "m-late",
            "Paling sering terlambat",
            "telat / pinjam",
            m_list(
                [m_row(n, nim, f"{a}/{b}", pct(a, b), True) for n, nim, a, b in LATE]
            )
            + m_foot("Hanya terlihat di Mode Admin."),
        )
        + m_sec(
            "m-gen",
            "Keaktifan per angkatan",
            "pernah pinjam",
            m_list(
                [
                    m_row(y, f"{a} dari {t} mahasiswa", f"{pct(a, t)}%", pct(a, t))
                    for y, a, t in GEN
                ]
            )
            + m_foot("Angkatan dibaca dari NIM: 133<strong>23</strong>018 → 2023."),
        )
        + m_sec(
            "m-long",
            "Peminjaman terlama",
            "batas 1 hari",
            m_list([m_row(n, u, d) for n, nim, u, d in LONGEST]),
        )
        + m_sec(
            "m-new",
            "Peminjam baru",
            "pertama kali pinjam",
            m_list([m_row(n, f"{angkatan(nim)} · {u}", d) for n, nim, u, d in NEW]),
        )
    )


def phone_page(tab, orbit, prefix):
    pressed = ' aria-pressed="true"'
    chips = "".join(f'<button type="button" class="m-chip"' + (pressed if c == "30 hari" else "") + f">{c}</button>" for c in ("7 hari", "30 hari", "Semester", "Semua", "Atur tanggal"))
    body = m_alat() if tab == "alat" else m_peminjam()
    return (
        f'<div class="app">{header("hp", orbit)}<main class="app-main"><div class="page page--admin an-m">'
        f'<div class="m-period" role="group" aria-label="Periode">{chips}</div>'
        '<p class="m-range num">16 Nov – 15 Des 2026 · dibanding 30 hari sebelumnya</p>'
        f"{tabs(tab, prefix)}{body}"
        '<section class="m-sec m-report" aria-labelledby="m-report"><h2 id="m-report" class="visually-hidden">Laporan</h2>'
        '<button type="button" class="btn btn--primary m-report__btn">Unduh laporan PDF</button>'
        '<p class="m-foot">Ringkasan, tab Alat dan tab Peminjam untuk periode ini.</p></section>'
        "</div></main></div>"
    )


# ---------------- output ----------------
SIZES = {"kiosk": (1360, "Station"), "pc": (1440, "Desktop"), "hp": (390, "HP")}
PREFIX = {"kiosk": "Kiosk", "pc": "PC", "hp": "HP"}
LOCAL_FIX = "<style>.app,.app-main{height:auto!important;min-height:0!important;overflow:visible!important} *{animation:none!important;transition:none!important}</style>"


def render(v, tab, orbit, prefix):
    return (
        phone_page(tab, orbit, prefix)
        if v == "hp"
        else desktop_page(v, tab, orbit, prefix)
    )


def main():
    bundle()
    os.makedirs(os.path.join(S, "root/project"), exist_ok=True)
    heights = {}
    hp = os.path.join(S, "heights.txt")
    if os.path.exists(hp):
        for line in open(hp):
            k, v = line.split()
            heights[k] = int(v)
    for v, (w, label) in SIZES.items():
        for tab in ("alat", "peminjam"):
            name = f"{PREFIX[v]}Analitik{tab.capitalize()}"
            open(os.path.join(S, "site", name + ".html"), "w").write(
                '<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                f'<link rel="stylesheet" href="bundle.css">{LOCAL_FIX}</head><body>{render(v, tab, "/static/assets/orbit-light.svg", "")}</body></html>'
            )
            h = heights.get(name, 2000)
            title = f"{label} · Analitik {tab.capitalize()}"
            open(os.path.join(S, "root/project", name + ".dc.html"), "w").write(
                f'<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n<script src="./support.js"></script>\n'
                f'<link rel="stylesheet" href="{CSS_BLOB}">\n</head>\n<body>\n<x-dc>\n<helmet>\n<style>\nbody{{margin:0}}\na{{color:#0a464e}}a:hover{{color:#062f34}}\n</style>\n</helmet>\n'
                f'<div style="width: {w}px">\n{render(v, tab, ORBIT_BLOB, PREFIX[v])}\n</div>\n</x-dc>\n'
                f'<script type="text/x-dc" data-dc-script data-props=\'{{"$preview":{{"width":{w},"height":{h}}}}}\'>\nclass Component extends DCLogic {{\n  renderVals() {{\n    return {{}};\n  }}\n}}\n</script>\n</body>\n</html>\n'
            )
    b = open(os.path.join(S, "bundle.css")).read()
    for k, v in FONTS.items():
        b = b.replace(v, "static/fonts/" + k)
    open(os.path.join(S, "site", "bundle.css"), "w").write(b)


main()
