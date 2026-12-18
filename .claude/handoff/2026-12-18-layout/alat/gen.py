"""Group "alat" mockups: Diambil tanpa izin marker, Analitik v2, A4 PDF report.

Chrome (header, menus, phone tabs) comes from the real pages rendered by the Flask test client (dump.py -> dump/*.html);
page bodies mirror the markup of static/js/admin_monitor.js, admin_welcome.js and admin_analytics.js, edited for v2.
usage: python3 gen.py   -> site/*.html (local preview) and root/project/*.dc.html (canvas artboards)
"""

import json
import os
import re

S = os.path.dirname(os.path.abspath(__file__))
REPO = "/home/ahmad/tpt-rfid/static/css/"
FONTS = {
    "Poppins-Light.woff2": "/_blob/1a266d2a425c2c99d956c3a8b370239f",
    "Poppins-Regular.woff2": "/_blob/7c062e9f1b060ea50fd17e92517fc2b1",
    "Poppins-SemiBold.woff2": "/_blob/4c11ad784cf94325d4b8221fed5ab1ee",
    "Poppins-Bold.woff2": "/_blob/ec23770e03afccbc1b0eaa7593542681",
}
BLOBS = {  # assets already on the canvas (2026-12-17-qr-login/blobs.json)
    "hero_itb.jpg": "/_blob/10498800b1a52785dd580ac495cf36bc",
    "Logo_Institut_Teknologi_Bandung.png": "/_blob/8648c13751e788c066c3233e0191578b",
    "Logo_Teknik_Fisika_wide.jpg": "/_blob/f8f5d313942551a2b8436d0b24d3862c",
    "orbit-light.svg": "/_blob/c6e4bc050166c4f04f671e2320eabdaa",
    "orbit.svg": "/_blob/0ab58825e86a3474d659c0acdfc92212",  # uploaded 2026-12-18 (dark wordmark for the A4 report)
}
_cb = os.path.join(S, "css_blob.txt")
CSS_BLOB = open(_cb).read().strip() if os.path.exists(_cb) else "bundle.css"
NB = "\u00a0"
PRESSED = ' aria-pressed="true"'
LAST = ' class="last"'
MODE = {"canvas": False}


def asset(name):
    return BLOBS[name] if MODE["canvas"] else "static/assets/" + name


def dur(h, m):
    return f"{h}{NB}j{NB}{m:02d}{NB}m"


def pct(a, b):
    return round(a / b * 100) if b else 0


# ======================= CSS bundle =======================
def bundle():
    parts = []
    for f in ["tokens.css", "ui.css", "pages.css", "phone-native.css"]:
        t = open(REPO + f).read()
        t = re.sub(r"html\[data-variant\]", "html", t)
        parts.append(t)
    parts.append(open(os.path.join(S, "alat.css")).read())
    parts.append(open(os.path.join(S, "a4.css")).read())
    b = "\n".join(parts)
    canvas = b
    for k, v in FONTS.items():
        canvas = canvas.replace("../fonts/" + k, v)
    canvas = canvas.replace("../assets/hero_itb.jpg", BLOBS["hero_itb.jpg"])
    open(os.path.join(S, "bundle.css"), "w").write(canvas)
    open(os.path.join(S, "site", "bundle.css"), "w").write(
        b.replace("../fonts/", "static/fonts/").replace("../assets/", "static/assets/")
    )


# ======================= chrome from the real pages =======================
def ptop(title, sub="", left="", right=""):
    """Round-4 phone title bar: left slot (logo only on Ringkasan, '‹ Kembali' on pushed screens, else empty),
    title (+ subtitle) centred as a block, one teal text action right."""
    lft = {
        "": "",
        "logo": f'<img class="orbit" src="{asset("orbit.svg")}" alt="Orbit" width="246" height="73">',
        "back": '<a class="topbar__back" href="#"><span aria-hidden="true">‹</span> Kembali</a>',
    }[left]
    s = f'<small class="ptop__sub">{sub}</small>' if sub else ""
    return (
        f'<header class="topbar topbar--admin ptop"><span class="ptop__left">{lft}</span>'
        f'<span class="ptop__title"><b>{title}</b>{s}</span><span class="ptop__right">{right}</span></header>'
    )


def chrome(page, variant, pbar=None):
    """Header block of a dumped page (station dump for St, remote dump for PC/HP)."""
    s = open(
        os.path.join(S, "dump", f"{page}-{'st' if variant == 'st' else 'pc'}.html")
    ).read()
    i = s.find('<header class="topbar topbar--admin topbar--kiosk">')
    j = s.find("</nav>", s.find('<nav class="site-nav"')) + len("</nav>")
    h = s[i:j]
    h = re.sub(r"/static/assets/([\w.-]+)\?v=\d+", lambda m: asset(m.group(1)), h)
    h = h.replace("--.--", "10.42")
    if pbar:
        h = re.sub(r'<header class="topbar topbar--admin ptop">.*?</header>', lambda _: ptop(*pbar), h, flags=re.S)
    return re.sub(r"\n\s*\n", "\n", h)


def credit():
    return (
        '<div class="credit page__credit"><div class="credit__head"><span class="credit__label">Developed with</span><span class="credit__rule" aria-hidden="true"></span></div>'
        f'<div class="credit__row"><img src="{asset("Logo_Institut_Teknologi_Bandung.png")}" alt="Institut Teknologi Bandung" width="32" height="32">'
        '<span class="credit__sep" aria-hidden="true"></span>'
        f'<img src="{asset("Logo_Teknik_Fisika_wide.jpg")}" alt="Teknik Fisika ITB" width="57" height="32">'
        '<span class="credit__name"><strong>Lab Fabrikasi</strong><span>TF ITB</span></span></div></div>'
    )


def app(variant, page, body, overlay="", back=True, pbar=None, page_cls=""):
    k = " on-kiosk" if variant == "st" else ""
    b = (
        '<a class="pback no-phone" href="#"><span aria-hidden="true">‹</span> Kembali</a>'
        if back
        else ""
    )
    return (
        f'<div class="app{k}">{chrome(page, variant, pbar)}<main class="app-main"><div class="page page--admin {page_cls}">'
        f"{b}{body}{credit()}</div></main></div>{overlay}"
    )


# ======================= 1. Alat page + unit detail + Ringkasan =======================
CLIP_ICON = '<svg class="btn__ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="6" width="13" height="12"></rect><path d="M16 10l5-3v10l-5-3"></path></svg>'
UNITS = [  # name, epc, kind, borrower, nim, borrowed, due
    ("Tang potong #1", "E200 0017 2211 01AA", "taken", "", "", "", ""),
    (
        "Multimeter #2",
        "E200 0017 2211 01A4",
        "overdue",
        "Fajar Nugroho",
        "13324066",
        "16 Des 2026, 13.05",
        "17 Des 2026, 13.05",
    ),
    (
        "Solder #1",
        "E200 0017 2211 01A1",
        "borrowed",
        "Dimas Pratama",
        "13323110",
        "18 Des 2026, 08.40",
        "19 Des 2026, 08.40",
    ),
    (
        "Obeng #1",
        "E200 0017 2211 01A5",
        "borrowed",
        "Nadia Putri",
        "13324058",
        "18 Des 2026, 09.15",
        "19 Des 2026, 09.15",
    ),
    ("Multimeter #1", "E200 0017 2211 01A3", "present", "", "", "", ""),
    ("Tang clipper #1", "E200 0017 2211 01A6", "present", "", "", "", ""),
    ("Tang clipper #2", "E200 0017 2211 01A7", "present", "", "", "", ""),
    ("Tang skun #1", "E200 0017 2211 01A9", "present", "", "", "", ""),
]
STATUS = {
    "present": ("Di rak", ""),
    "borrowed": ("Dipinjam", ""),
    "overdue": ("Terlambat", "status--warn"),
}


def person(name, nim):
    return f'<div class="person-cell"><span class="person-cell__blank" aria-hidden="true"></span><div><span>{name}</span><span class="sub">{nim}</span></div></div>'


def unit_rows():
    out = ""
    for n, epc, kind, who, nim, at, due in UNITS:
        menu = '<button type="button" class="btn btn--secondary btn--sm rowmenu__button" aria-haspopup="menu" aria-expanded="false">Kelola <span class="rowmenu__caret" aria-hidden="true">▾</span></button>'
        if kind == "taken":
            st = (
                '<span class="taken"><span class="legend__item"><span class="unit-mark unit-mark--missing" aria-hidden="true"></span>'
                '<span class="status status--danger">Diambil tanpa izin</span></span>'
                '<span class="taken__meta num">sejak 14.20 · 32 menit</span><a class="taken__clip" href="#">Lihat klip</a></span>'
            )
            out += (
                f'<tr class="row--taken"><td data-label="Alat"><a class="unitlink" href="#">{n}</a><span class="sub num">{epc}</span></td>'
                '<td data-label="Peminjam"><span class="muted">Tanpa sesi</span></td><td class="num taken-when" data-label="Dipinjam">18 Des 2026, 14.20<span class="taken-m">Diambil 14.20 · 32 menit · <a class="taken__clip" href="#">Lihat klip</a></span></td>'
                f'<td class="num" data-label="Batas kembali"></td><td data-label="Status">{st}</td><td class="actions" data-label="Tindakan">{menu}</td></tr>'
            )
            continue
        lab, cls = STATUS[kind]
        st = f'<span class="legend__item"><span class="unit-mark unit-mark--{kind}" aria-hidden="true"></span><span class="status {cls}">{lab}</span></span>'
        p = person(who, nim) if who else '<span class="muted">-</span>'
        out += (
            f'<tr><td data-label="Alat"><a class="unitlink" href="#">{n}</a><span class="sub num">{epc}</span></td><td data-label="Peminjam">{p}</td>'
            f'<td class="num" data-label="Dipinjam">{at}</td><td class="num{" status status--warn" if kind == "overdue" else ""}" data-label="Batas kembali"><span class="due-l">{due}</span><span class="due-s">{" ".join(due.split()[:2])}</span></td>'
            f'<td data-label="Status">{st}</td><td class="actions" data-label="Tindakan">{menu}</td></tr>'
        )
    return out


def alat_body():
    return (
        '<div class="page-head"><div><h1>Monitor Alat</h1><p>Status rak dan peminjaman. Unit yang diambil tanpa izin selalu di paling atas.</p></div>'
        '<div class="page-head__actions"><span class="section-head__meta num">Diperbarui 10.42</span>'
        '<a class="btn btn--primary no-phone" href="#">Tambah alat / foto</a></div></div>'
        '<section class="section" aria-labelledby="loans-title"><div class="section-head"><h2 id="loans-title">Alat dan peminjaman</h2>'
        '<span class="section-head__meta">3 dipinjam · 1 terlambat · 1 diambil tanpa izin · 8 alat</span></div>'
        '<div class="toolbar"><div class="field field--grow"><label class="field__label" for="loan-search">Cari</label>'
        '<input class="input input--sm" id="loan-search" type="search" placeholder="Nama alat, peminjam, atau NIM"></div>'
        '<div class="field field--half" data-sheet><label class="field__label" for="loan-status">Status</label><select class="input input--sm" id="loan-status">'
        "<option>Semua alat</option><option>Dipinjam</option><option>Terlambat</option><option>Diambil tanpa izin</option></select></div>"
        '<div class="field field--half" data-sheet><label class="field__label" for="loan-date">Dipinjam</label><select class="input input--sm" id="loan-date"><option>Kapan saja</option></select></div></div>'
        '<p class="field__hint">Ketuk nama alat untuk detail unit dan klip kamera. Diambil tanpa izin = alat keluar dari rak tanpa sesi KTM atau QR; tanda ini hilang sendiri saat alat terbaca lagi di rak.</p>'
        '<div class="table-scroll" tabindex="0" role="region" aria-label="Alat dan peminjaman"><table class="table"><thead><tr><th scope="col">Alat</th><th scope="col">Peminjam</th><th scope="col">Dipinjam</th>'
        '<th scope="col">Batas kembali</th><th scope="col">Status</th><th scope="col"><span class="visually-hidden">Tindakan</span></th></tr></thead>'
        f"<tbody id=\"loans-body\">{unit_rows()}</tbody></table></div></section>"
    )


def unit_detail():
    return (
        '<div class="mock-backdrop" aria-hidden="true"></div>'
        '<div class="udetail" role="dialog" aria-modal="true" aria-labelledby="ud-title"><div class="sheet__grab no-desk" aria-hidden="true"></div>'
        '<div class="udetail__head"><div class="tool-photo tool-photo--md"><span class="tool-photo__initials" aria-hidden="true">TP</span></div>'
        '<div class="udetail__title"><h2 id="ud-title">Tang potong #1</h2><span class="sub num">EPC E200 0017 2211 01AA</span></div>'
        '<button type="button" class="dialog__close" aria-label="Tutup">×</button></div>'
        '<div class="udetail__body"><div>'
        '<div class="ustate"><div class="ustate__t"><span class="unit-mark unit-mark--missing" aria-hidden="true"></span>Diambil tanpa izin</div>'
        '<p class="num">Sejak 18 Des 2026, 14.20 (32 menit). Alat keluar dari rak tanpa sesi KTM atau QR.</p>'
        '<p class="muted">Tanda ini hilang sendiri saat alat terbaca lagi di rak. Tidak ada yang perlu ditutup.</p></div>'
        '<div class="clip"><div class="clip__frame" role="img" aria-label="Cuplikan klip kamera"><span class="clip__play"></span>'
        '<span class="clip__stamp">Kamera rak · 18 Des 2026 14.19.40</span><span class="clip__len">0.30</span></div>'
        '<p class="clip__cap">Klip 30 detik: 20 detik sebelum dan 10 detik sesudah alat keluar.</p></div>'
        "</div><div>"
        '<dl class="udl"><div><dt>Jenis</dt><dd>Tang potong (1 unit)</dd></div><div><dt>Peminjam</dt><dd>Tanpa sesi</dd></div>'
        '<div><dt>Terakhir terbaca di rak</dt><dd class="num">18 Des, 14.19</dd></div><div><dt>Pembaca</dt><dd class="num">R1 0% · R2 0%</dd></div></dl>'
        '<div class="uhist"><h3>Riwayat unit</h3><ol>'
        '<li><span>18 Des, 14.20</span><span class="is-taken">Diambil tanpa izin</span></li>'
        "<li><span>17 Des, 15.02</span><span>Dipinjam Rizky Ananda, kembali 16.40</span></li>"
        "<li><span>16 Des, 09.10</span><span>Dipinjam Nadia Putri, kembali 11.55</span></li></ol></div>"
        "</div></div>"
        f'<div class="dialog__actions"><a class="btn btn--secondary" href="#">Riwayat lengkap</a><a class="btn btn--primary" href="#">{CLIP_ICON}Lihat klip</a></div></div>'
    )


def ringkasan_body():
    loans = [
        ("Multimeter #2", "Fajar Nugroho", "Terlambat 21 jam", True),
        ("Solder #1", "Dimas Pratama", "Kembali besok 08.40", False),
        ("Obeng #1", "Nadia Putri", "Kembali besok 09.15", False),
    ]
    li = "".join(
        f'<li><a href="#"><span><strong>{n}</strong><span class="sub">{w}</span></span><span class="dash-loans__due{" dash-loans__due--late" if late else ""}">{d}</span></a></li>'
        for n, w, d, late in loans
    )
    return (
        '<section class="dash-hero" aria-labelledby="hero-title"><p class="eyebrow">Ringkasan hari ini</p><h1 class="hero" id="hero-title">Admin</h1>'
        '<p id="hero-date" class="hero-sub num">Jumat, 18 Desember 2026</p></section>'
        '<a class="dash-flag" href="#"><span class="unit-mark unit-mark--missing" aria-hidden="true"></span>'
        '<span class="dash-flag__text"><span><strong>Tang potong #1</strong> diambil tanpa izin</span>'
        '<span class="sub num">sejak 14.20 · hilang sendiri saat kembali ke rak</span></span><span class="dash-flag__go">Lihat klip ›</span></a>'
        '<div class="stats stats--3" aria-label="Ringkasan">'
        '<a class="stat" href="#"><span class="stat__num num">3</span><span class="stat__label">Dipinjam</span></a>'
        '<a class="stat stat--warn stat--on" href="#"><span class="stat__num num">1</span><span class="stat__label">Terlambat</span></a>'
        '<a class="stat" href="#"><span class="stat__num num">4 / 8</span><span class="stat__label">Di rak</span></a></div>'
        '<section class="section" aria-labelledby="dash-loans-title"><div class="section-head"><h2 id="dash-loans-title">Sedang dipinjam</h2>'
        f'<a class="section-head__meta" href="#">Lihat semua</a></div><ul class="dash-loans">{li}</ul></section>'
        '<section class="section" aria-labelledby="devices-title"><div class="section-head"><h2 id="devices-title">Perangkat</h2></div>'
        '<dl class="devices"><div><dt>Pembaca UHF</dt><dd>Terhubung</dd></div><div><dt>Pembaca KTM (NFC)</dt><dd>Terhubung</dd></div>'
        "<div><dt>Kamera</dt><dd>Aktif</dd></div><div><dt>Kondisi kamera</dt><dd>Normal</dd></div></dl></section>"
    )


# ======================= 1b. Keamanan: clips of "Diambil tanpa izin" + camera condition =======================
# kind, title, when, clip, state, state_cls; first row = the event opened from Alat ("Lihat klip")
EVENTS = [
    ("taken", "Tang potong #1", "18 Des, 14.20", "open", "Belum kembali · 32 menit", "danger"),
    ("cam", "Dugaan kamera tertutup", "18 Des, 07.12", "photo", "Pulih 07.18", ""),
    ("taken", "Obeng #1", "17 Des, 16.05", "clip", "Kembali ke rak 16.21", ""),
    ("taken", "Multimeter #1", "12 Des, 10.40", "clip", "Kembali ke rak 10.44", ""),
    ("taken", "Solder #1", "2 Des, 13.10", "gone", "Kembali ke rak 13.30", ""),
    ("cam", "Kamera tidak tersedia", "1 Des, 08.00", "", "Pulih 08.09", ""),
]
SEL = ' class="row--sel"'
KIND = {"taken": "Diambil tanpa izin", "cam": "Kamera"}
STORAGE = '<div class="kstore"><div class="kstore__t"><span>Penyimpanan klip</span><span class="num">6,2 dari 8 GB</span></div>' \
    '<span class="abar"><span style="width: 78%"></span></span>' \
    '<p>Bila penyimpanan penuh, klip tertua dihapus otomatis; catatan kejadian tetap ada. Klip adalah dokumentasi, bukan bukti identitas.</p></div>'


def k_clip_cell(c):
    return {
        "open": '<span class="kopen">Sedang dibuka</span>',
        "photo": '<a href="#">Lihat foto</a>',
        "clip": '<a href="#">Putar klip</a>',
        "gone": '<span class="muted">Klip dihapus (penyimpanan penuh)</span>',
        "": '<span class="muted">-</span>',
    }[c]


def k_player():
    return (
        '<div class="kplayer"><div class="clip__frame" role="img" aria-label="Klip kamera rak, Tang potong #1 keluar dari rak"><span class="clip__play"></span>'
        '<span class="clip__stamp">Kamera rak · 18 Des 2026 14.19.43</span><span class="clip__len">0.30</span></div>'
        '<div class="kseek"><button type="button" class="btn btn--secondary btn--sm">Putar</button>'
        '<div class="kseek__track" role="slider" aria-label="Posisi klip" aria-valuemin="-20" aria-valuemax="10" aria-valuenow="-20" aria-valuetext="20 detik sebelum alat keluar">'
        '<i class="kseek__mark" style="left: 66.67%"></i></div><span class="num kseek__t">-20 s</span></div>'
        '<div class="kseek__x"><span>20 detik sebelum</span><span class="kseek__xm">Alat keluar 14.20.03</span><span>10 detik sesudah</span></div></div>'
    )


def k_event():
    return (
        '<div class="kev">' + k_player() +
        '<div class="kev__info"><p class="kev__from">Dibuka dari Alat</p><h2 id="kev-title">Tang potong #1</h2>'
        '<div class="ustate"><div class="ustate__t"><span class="unit-mark unit-mark--missing" aria-hidden="true"></span>Diambil tanpa izin</div>'
        '<p class="num">Sejak 18 Des 2026, 14.20 (32 menit). Belum terbaca lagi di rak.</p>'
        '<p class="muted">Kejadian ini selesai sendiri saat alat kembali ke rak.</p></div>'
        '<dl class="udl"><div><dt>Peminjam</dt><dd>Tanpa sesi</dd></div><div><dt>Klip</dt><dd class="num">14.19.43 - 14.20.13</dd></div>'
        '<div><dt>Foto saat keluar</dt><dd><a href="#">Lihat foto</a></dd></div></dl>'
        '<a class="kev__unit" href="#">Lihat unit di Alat ›</a></div></div>'
    )


def k_filters():
    n_t = sum(e[0] == "taken" for e in EVENTS)
    return (
        '<div class="kchips" role="group" aria-label="Saring kejadian">'
        f'<button type="button" aria-pressed="true">Semua <span class="num">{len(EVENTS)}</span></button>'
        f'<button type="button">Diambil tanpa izin <span class="num">{n_t}</span></button>'
        f'<button type="button">Kamera <span class="num">{len(EVENTS) - n_t}</span></button></div>'
    )


def keamanan_desktop():
    rows = ""
    for kind, t, when, c, st, sc in EVENTS:
        mark = "missing" if kind == "taken" else "cam"
        stc = f' class="status status--{sc}"' if sc else ""
        rows += (
            f'<tr{SEL if c == "open" else ""}><td><span class="kev-name"><span class="unit-mark unit-mark--{mark}" aria-hidden="true"></span>'
            f'<span><strong>{t}</strong><span class="sub">{KIND[kind]}</span></span></span></td>'
            f'<td class="num">{when}</td><td>{k_clip_cell(c)}</td><td><span{stc}>{st}</span></td></tr>'
        )
    return (
        '<div class="page-head"><div><h1>Keamanan</h1><p>Klip kamera saat alat diambil tanpa izin, dan kondisi kamera rak.</p></div>'
        '<span class="kcam"><span class="kcam__dot" aria-hidden="true"></span>Kamera normal</span></div>'
        '<div class="atabs" role="tablist" aria-label="Bagian"><a href="#" role="tab" aria-selected="true">Kejadian</a><a href="#" role="tab" aria-selected="false">Wajah admin</a><a href="#" role="tab" aria-selected="false">Login admin</a></div>'
        f'<section class="section" aria-labelledby="kev-title">{k_event()}</section>'
        '<section class="section" aria-labelledby="kl-title"><div class="section-head"><h2 id="kl-title">Kejadian terbaru</h2>'
        '<span class="section-head__meta">100 kejadian terakhir · waktu WIB</span></div>'
        f'{k_filters()}<table class="table ktable"><thead><tr><th scope="col">Kejadian</th><th scope="col">Waktu</th><th scope="col">Klip / foto</th><th scope="col">Keadaan</th></tr></thead>'
        f'<tbody>{rows}</tbody></table>{STORAGE}</section>'
    )


def keamanan_phone():
    li = ""
    for kind, t, when, c, st, sc in EVENTS:
        mark = "missing" if kind == "taken" else "cam"
        right = {"open": '<span class="kopen">Dibuka</span>', "clip": '<a href="#">Putar</a>', "photo": '<a href="#">Foto</a>'}.get(c, "")
        meta = f'{KIND[kind]} · {when}' if kind == "taken" else when
        tail = " · klip dihapus" if c == "gone" else ""
        li += (
            f'<li class="krow{" krow--sel" if c == "open" else ""}"><span class="unit-mark unit-mark--{mark}" aria-hidden="true"></span>'
            f'<span class="krow__main"><span class="krow__name">{t}</span><span class="krow__meta num">{meta}</span>'
            f'<span class="krow__st{" krow__st--danger" if sc else ""}">{st}{tail}</span></span><span class="krow__go">{right}</span></li>'
        )
    seg = "".join(
        f'<button type="button" role="tab" aria-selected="{str(i == 0).lower()}"{PRESSED if i == 0 else ""}>{x}</button>'
        for i, x in enumerate(("Kejadian", "Wajah admin", "Login"))
    )
    return (
        '<div class="page-head"><div><h1>Keamanan</h1></div></div>'
        f'<div class="m-seg kseg" role="tablist" aria-label="Bagian">{seg}</div>'
        f'<section class="kev-m" aria-labelledby="kev-title">{k_event()}</section>'
        '<section class="m-sec" aria-labelledby="kl-title"><div class="m-h"><h2 id="kl-title">Kejadian terbaru</h2><span class="m-h__meta">WIB</span></div>'
        f'{k_filters()}<ul class="klist">{li}</ul>{STORAGE}</section>'
    )


# ======================= 2. Analitik v2 =======================
# name, units, loans, usage %, times every unit was out, hours every unit was out, avg duration, late
TYPES = [
    ("Solder", 1, 31, 78, 22, 189, dur(4, 10), 3),
    ("Multimeter", 2, 34, 52, 9, 18, dur(3, 5), 1),
    ("Obeng", 1, 18, 40, 17, 97, dur(1, 45), 4),
    ("Tang clipper", 2, 22, 31, 0, 0, dur(2, 20), 0),
    ("Tang potong", 1, 14, 27, 13, 65, dur(2, 50), 1),
    ("Tang skun", 1, 7, 9, 7, 22, dur(1, 30), 0),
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
    ("Tang clipper #1", 22),
    ("Multimeter #1", 20),
    ("Obeng #1", 18),
    ("Multimeter #2", 14),
]
RARE_UNITS = [
    ("Tang clipper #2", 0, "tidak dipinjam dalam periode ini"),
    ("Tang skun #1", 7, "terakhir 2 Des"),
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
GEN = [("2025", 6, 28), ("2024", 14, 25), ("2023", 12, 22), ("2022", 6, 16)]
NEW = [
    ("Intan Lestari", "13325031", "Solder #1", "12 Des"),
    ("Yoga Saputra", "13325047", "Multimeter #1", "9 Des"),
    ("Bagas Wicaksono", "13325012", "Obeng #1", "2 Des"),
    ("Rani Kusuma", "13324088", "Tang clipper #1", "25 Nov"),
]
LONGEST = [
    ("Rizky Ananda", "13323041", "Solder #1", f"1{NB}hari{NB}3{NB}j"),
    ("Fajar Nugroho", "13324066", "Multimeter #2", f"22{NB}j{NB}10{NB}m"),
    ("Putri Maharani", "13324017", "Obeng #1", f"19{NB}j{NB}40{NB}m"),
]
EMPTY_TOTAL = sum(t[4] for t in TYPES)
RANGE = "16 Nov - 15 Des 2026"
PEAK = "Selasa pukul 14.00-16.00"

KPI_ALAT = [
    ("126", "Peminjaman", "↑ 18% dari periode lalu", "up", False),
    ("4 / 8", "Unit sedang dipinjam", "saat ini", "", False),
    (
        str(EMPTY_TOTAL),
        "Kali alat habis di rak",
        "terbanyak Solder (22 kali)",
        "warn",
        True,
    ),
    ("Sel 14.00", "Jam paling ramai", "Selasa 14.00-16.00", "", False),
]
KPI_PEM = [
    ("38", "Peminjam aktif", "dari 91 di Daftar NIM", "", False),
    ("4", "Peminjam baru", "pertama kali pinjam", "", False),
    ("93%", "Kembali tepat waktu", "↑ 3 poin dari periode lalu", "up", False),
    (dur(3, 20), "Rata-rata lama pinjam", "batas 1 hari", "", False),
]
# Perlu perhatian, not alarm-based. (tag, name, sentence)
NOTES = [
    (
        "Sering habis",
        "Solder",
        "semua unit sedang dipinjam 22 kali dalam periode ini, total 189 jam (78% dari jam buka lab). Pertimbangkan menambah unit.",
    ),
    (
        "Sering terlambat",
        "Obeng",
        "4 dari 18 peminjaman dikembalikan lewat dari batas 1 hari.",
    ),
    (
        "Tidak pernah dipinjam",
        "Tang clipper #2",
        "tidak dipinjam sama sekali dalam periode ini, sementara Tang clipper #1 dipinjam 22 kali.",
    ),
    (
        "Belum ada unit",
        "Obeng set",
        "jenis ini sudah terdaftar tetapi belum punya unit, jadi belum bisa dipinjam.",
    ),
]
KEY = [
    (
        "Pemakaian",
        "berapa persen jam buka lab alat itu sedang di luar rak (dipinjam). Jenis dengan 2 unit dihitung rata-rata.",
    ),
    (
        "Habis di rak",
        "semua unit satu jenis sedang dipinjam, jadi tidak ada yang bisa diambil. Angka kedua = total lamanya.",
    ),
    (
        "Jam buka lab",
        "Senin-Jumat 07.00-18.00 WIB. Malam dan akhir pekan tidak dihitung.",
    ),
]
DL_ICON = '<svg class="btn__ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"></path></svg>'


def bar(p, warn=False, cls="abar"):
    return f'<span class="{cls}{" " + cls + "--warn" if warn else ""}"><span style="width: {p}%"></span></span>'


def hint(t):
    return f'<p class="field__hint">{t}</p>'


def sec(id_, title, meta, body, head_cls=""):
    m = f'<span class="section-head__meta">{meta}</span>' if meta else ""
    return f'<section class="section" aria-labelledby="{id_}"><div class="section-head{head_cls}"><h2 id="{id_}">{title}</h2>{m}</div>{body}</section>'


def heat_grid(step=1):
    hours = "".join(
        f'<span class="heat__h num">{f"{h:02d}" if (h - 7) % step == 0 else ""}</span>'
        for h in range(7, 18)
    )
    g = "<span></span>" + hours
    for d, vals in HEAT.items():
        g += f'<span class="heat__d">{d}</span>' + "".join(
            f'<span class="heat__c l{v}"></span>'
            if v
            else '<span class="heat__c"></span>'
            for v in vals
        )
    return f'<div class="heat" role="img" aria-label="Peminjaman per hari dan jam; paling ramai {PEAK}">{g}</div>'


HEAT_LEGEND = '<div class="heat-legend"><span>Sepi</span><span class="heat__c"></span><span class="heat__c l1"></span><span class="heat__c l2"></span><span class="heat__c l3"></span><span class="heat__c l4"></span><span>Ramai</span></div>'
HEAT_HINT = f"Paling ramai: {PEAK}. Makin gelap kotaknya, makin banyak peminjaman dimulai di jam itu."
TREND_HINT = "Jumlah peminjaman per minggu. Batang paling gelap = minggu terakhir."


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


def stats(items):
    out = '<div class="stats" aria-label="Ringkasan periode">'
    for num, label, delta, cls, on in items:
        d = (
            f'<span class="stat__delta stat__delta--{cls}">{delta}</span>'
            if delta and cls
            else (f'<span class="stat__delta">{delta}</span>' if delta else "")
        )
        out += f'<div class="stat{" stat--on stat--warn" if on else ""}"><span class="stat__num num">{num}</span><span class="stat__label">{label}</span>{d}</div>'
    return out + "</div>"


def rank_li(name, sub, p, val, warn=False):
    s = f'<span class="sub">{sub}</span>' if sub else ""
    return f'<li><span><strong>{name}</strong>{s}</span>{bar(p, warn)}<span class="num">{val}</span></li>'


def note_html():
    li = "".join(
        f'<li><span class="anote__tag">{t}</span><span><strong>{n}:</strong> {x}</span></li>'
        for t, n, x in NOTES
    )
    return f'<section class="anote" aria-labelledby="note-alat"><h2 id="note-alat">Perlu perhatian</h2><ul>{li}</ul></section>'


def key_html():
    dl = "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in KEY)
    return f'<aside class="akey" aria-label="Keterangan"><h3>Keterangan</h3><dl>{dl}</dl></aside>'


def empty_cell(n, h):
    return f"{n} kali · {h}{NB}j" if n else "Tidak pernah"


def d_alat():
    rows = (
        "".join(
            f'<tr><td><strong>{n}</strong><span class="sub">{u} unit</span></td><td class="num">{k} kali</td>'
            f'<td><span class="abar-cell">{bar(p, p >= 70)}<span class="num">{p}%</span></span></td>'
            f'<td class="num{" status status--warn" if e >= 15 else ""}">{empty_cell(e, eh)}</td><td class="num">{lama}</td><td class="num">{t} kali</td></tr>'
            for n, u, k, p, e, eh, lama, t in TYPES
        )
        + '<tr><td><strong>Obeng set</strong><span class="sub">0 unit</span></td><td class="num">-</td><td><span class="sub">Belum ada unit</span></td><td></td><td></td><td></td></tr>'
    )
    return (
        stats(KPI_ALAT)
        + note_html()
        + '<section class="section" aria-labelledby="t-jenis" style="margin-bottom:0"><div class="section-head"><h2 id="t-jenis">Pemakaian per jenis</h2></div>'
        + '<table class="table"><thead><tr><th scope="col">Jenis</th><th scope="col">Dipinjam</th><th scope="col" style="width: 24%">Pemakaian</th><th scope="col">Habis di rak</th><th scope="col">Rata-rata lama pinjam</th><th scope="col">Terlambat kembali</th></tr></thead>'
        + f"<tbody>{rows}</tbody></table></section>"
        + key_html()
        + '<div class="agrid" style="margin-top:0">'
        + sec(
            "t-heat",
            "Waktu ramai",
            "peminjaman per jam · WIB",
            heat_grid() + HEAT_LEGEND + hint(HEAT_HINT),
        )
        + sec(
            "t-trend", "Tren mingguan", "8 minggu terakhir", trend() + hint(TREND_HINT)
        )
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
            + hint("Termasuk unit yang tidak dipinjam sama sekali dalam periode ini."),
        )
        + "</div>"
    )


def d_peminjam():
    gen_rows = "".join(
        f'<tr><td><strong>{y}</strong></td><td><span class="abar-cell">{bar(pct(a, t))}<span class="num">{pct(a, t)}%</span></span></td><td class="num">{a} dari {t}</td></tr>'
        for y, a, t in GEN
    )
    new_rows = "".join(
        f'<tr><td><strong>{n}</strong><span class="sub num">{nim}</span></td><td class="num">20{nim[3:5]}</td><td>{u}</td><td class="num">{d}</td></tr>'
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
            "terlambat dari total pinjam",
            '<ol class="arank">'
            + "".join(
                rank_li(n, nim, pct(a, b), f"{a} dari {b}", True)
                for n, nim, a, b in LATE
            )
            + "</ol>",
        )
        + '</div><div class="agrid">'
        + sec(
            "p-gen",
            "Keaktifan per angkatan",
            "dari Daftar NIM",
            '<table class="table"><thead><tr><th scope="col">Angkatan</th><th scope="col" style="width: 50%">Pernah meminjam</th><th scope="col">Mahasiswa</th></tr></thead>'
            f"<tbody>{gen_rows}</tbody></table>",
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
            '<table class="table"><thead><tr><th scope="col">Peminjam</th><th scope="col">Angkatan</th><th scope="col">Alat pertama</th><th scope="col">Tanggal</th></tr></thead>'
            f"<tbody>{new_rows}</tbody></table>",
        )
    )


def tabs(tab, prefix):
    a = f'<a href="{prefix}AnalitikAlat.dc.html" role="tab" aria-selected="{str(tab == "alat").lower()}">Alat</a>'
    p = f'<a href="{prefix}AnalitikPeminjam.dc.html" role="tab" aria-selected="{str(tab == "peminjam").lower()}">Peminjam</a>'
    return f'<div class="atabs" role="tablist" aria-label="Sudut pandang">{a}{p}</div>'


def analitik_desktop(tab, prefix):
    body = d_alat() if tab == "alat" else d_peminjam()
    return (
        '<div class="page-head"><div><h1>Analitik</h1><p>Pola pemakaian alat dan kebiasaan peminjam. Semua waktu WIB.</p></div>'
        f'<div class="anhead-actions"><button type="button" class="btn btn--primary">{DL_ICON}Unduh laporan PDF</button>'
        '<span class="section-head__meta">Alat dan Peminjam dalam satu file</span></div></div>'
        '<form class="toolbar history-filter" novalidate>'
        '<div class="field"><label class="field__label" for="an-start">Dari</label><input class="input input--sm" id="an-start" type="date" value="2026-11-16"></div>'
        '<div class="field"><label class="field__label" for="an-end">Sampai</label><input class="input input--sm" id="an-end" type="date" value="2026-12-15"></div>'
        '<button type="submit" class="btn btn--secondary btn--sm">Terapkan</button>'
        '<div class="quick-ranges" role="group" aria-label="Periode cepat"><button type="button" class="linkbtn">7 hari</button><button type="button" class="linkbtn" aria-pressed="true">30 hari</button><button type="button" class="linkbtn">Semester</button><button type="button" class="linkbtn">Semua</button></div>'
        f'<span class="section-head__meta history-count num">{RANGE}</span></form>'
        f"{tabs(tab, prefix)}{body}"
    )


# ----- phone -----
def m_kpis(items):
    out = '<div class="m-kpis" aria-label="Ringkasan periode">'
    for num, label, delta, cls, on in items:
        c = f" m-kpi__d--{cls}" if cls else ""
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
        f'<li><span class="m-note__dot" aria-hidden="true"></span><span><span class="m-note__tag">{t}</span><strong>{n}:</strong> {x}</span></li>'
        for t, n, x in NOTES
    )
    types = [
        m_row(
            n,
            f"{u} unit · dipinjam {k} kali · terlambat {t}<br>"
            + (f"habis di rak {e} kali ({eh}{NB}j)" if e else "tidak pernah habis di rak"),
            f"{p}%",
            p,
            p >= 70,
            f"rata-rata {lama}",
        )
        for n, u, k, p, e, eh, lama, t in TYPES
    ]
    types.append(m_row("Obeng set", "Belum ada unit", "-"))
    key = "".join(f"<p><strong>{a}:</strong> {b}</p>" for a, b in KEY)
    return (
        m_kpis(KPI_ALAT)
        + f'<section class="m-sec m-note" aria-labelledby="m-note"><h2 id="m-note" class="m-note__h">Perlu perhatian</h2><ul>{notes}</ul></section>'
        + m_sec(
            "m-jenis",
            "Pemakaian per jenis",
            "",
            m_list(types)
            + f'<aside class="m-key" aria-label="Keterangan"><b>Keterangan</b>{key}</aside>',
        )
        + m_sec(
            "m-heat",
            "Waktu ramai",
            "WIB",
            heat_grid(2) + HEAT_LEGEND + m_foot(HEAT_HINT),
        )
        + m_sec(
            "m-trend", "Tren mingguan", "8 minggu", trend(True) + m_foot(TREND_HINT)
        )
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
            "terlambat / pinjam",
            m_list(
                [
                    m_row(n, nim, f"{a} dari {b}", pct(a, b), True)
                    for n, nim, a, b in LATE
                ]
            ),
        )
        + m_sec(
            "m-gen",
            "Keaktifan per angkatan",
            "pernah meminjam",
            m_list(
                [
                    m_row(y, f"{a} dari {t} mahasiswa", f"{pct(a, t)}%", pct(a, t))
                    for y, a, t in GEN
                ]
            ),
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
            m_list([m_row(n, f"20{nim[3:5]} · {u}", d) for n, nim, u, d in NEW]),
        )
    )


def analitik_phone(tab, prefix):
    seg = "".join(
        '<button type="button"' + (PRESSED if c == "30 hari" else "") + f">{c}</button>"
        for c in ("7 hari", "30 hari", "Semester", "Semua")
    )
    return (
        f'<div class="an-m" style="display:block"><div class="m-seg" role="group" aria-label="Periode">{seg}</div>'
        f'<p class="m-range2 num"><span>{RANGE}</span><a href="#">Atur tanggal</a></p>'
        f"{tabs(tab, prefix)}{m_alat() if tab == 'alat' else m_peminjam()}</div>"
    )


# ======================= 3. A4 report =======================
def a4_head(first):
    if first:
        return (
            f'<header class="a4-head"><img class="a4-logo" src="{asset("orbit.svg")}" alt="Orbit">'
            '<div class="a4-head__r"><h1>Laporan Analitik</h1>'
            f'<p class="num">Periode {RANGE} · dibanding 30 hari sebelumnya</p><p class="num">Dibuat 18 Des 2026, 10.42 WIB</p></div></header>'
        )
    return (
        f'<header class="a4-head a4-head--run"><img class="a4-logo a4-logo--sm" src="{asset("orbit.svg")}" alt="Orbit">'
        f'<p class="num">Laporan Analitik · {RANGE}</p></header>'
    )


def a4_foot(n, total):
    return (
        '<footer class="a4-foot"><div class="a4-credit"><div class="a4-credit__r1"><span>Developed with</span><i></i></div>'
        f'<div class="a4-credit__r2"><img src="{asset("Logo_Institut_Teknologi_Bandung.png")}" alt="Institut Teknologi Bandung"><b></b>'
        f'<img src="{asset("Logo_Teknik_Fisika_wide.jpg")}" alt="Teknik Fisika ITB"><span><strong>Lab Fabrikasi</strong><span>TF ITB</span></span>'
        f'<span class="a4-page num">Halaman {n} dari {total}</span></div></div></footer>'
    )


def a4_kpis(items):
    return (
        '<div class="a4-kpis">'
        + "".join(
            f'<div class="a4-kpi{" a4-kpi--warn" if on else ""}"><b class="num">{num}</b><span>{label}</span><small>{d}</small></div>'
            for num, label, d, _c, on in items
        )
        + "</div>"
    )


def a4_h(t, meta=""):
    m = f"<span>{meta}</span>" if meta else ""
    return f'<div class="a4-h"><h3>{t}</h3>{m}</div>'


def a4_bar(p, warn=False):
    return f'<span class="a4-bar{" a4-bar--warn" if warn else ""}"><i style="width:{p}%"></i></span>'


def a4_rank(rows, warn=False):
    return (
        '<table class="a4-t a4-t--rank"><tbody>'
        + "".join(
            f'<tr><td><strong>{n}</strong>{f"<small>{s}</small>" if s else ""}</td><td class="a4-t__bar">{a4_bar(p, warn)}</td><td class="num r">{v}</td></tr>'
            for n, s, p, v in rows
        )
        + "</tbody></table>"
    )


def a4_page(n, total, body):
    return f'<div class="a4">{a4_head(n == 1)}<div class="a4-body">{body}</div>{a4_foot(n, total)}</div>'


def a4_pages():
    types = (
        "".join(
            f'<tr><td><strong>{n}</strong><small>{u} unit</small></td><td class="num r">{k}</td><td class="a4-t__bar">{a4_bar(p, p >= 70)}</td><td class="num r">{p}%</td>'
            f'<td class="num r{" warn" if e >= 15 else ""}">{empty_cell(e, eh)}</td><td class="num r">{lama}</td><td class="num r">{t}</td></tr>'
            for n, u, k, p, e, eh, lama, t in TYPES
        )
        + '<tr><td><strong>Obeng set</strong><small>0 unit</small></td><td class="r">-</td><td colspan="5"><small>Belum ada unit</small></td></tr>'
    )
    notes = "".join(
        f"<li><b>{t}</b><span><strong>{n}:</strong> {x}</span></li>"
        for t, n, x in NOTES
    )
    key = "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in KEY)
    p1 = (
        '<h2 class="a4-sec">Alat</h2>'
        + a4_kpis(KPI_ALAT)
        + f'<section class="a4-note"><h3>Perlu perhatian</h3><ul>{notes}</ul></section>'
        + a4_h("Pemakaian per jenis")
        + '<table class="a4-t"><thead><tr><th>Jenis</th><th class="r">Dipinjam</th><th colspan="2">Pemakaian</th><th class="r">Habis di rak</th><th class="r">Rata-rata lama</th><th class="r">Terlambat</th></tr></thead>'
        + f"<tbody>{types}</tbody></table>"
        + f'<aside class="a4-key"><h4>Keterangan</h4><dl>{key}</dl></aside>'
    )
    hours = "".join(f"<span>{h:02d}</span>" for h in range(7, 18))
    grid = '<div class="a4-heat"><span></span>' + hours
    for d, vals in HEAT.items():
        grid += f"<span>{d}</span>" + "".join(f'<i class="l{v}"></i>' for v in vals)
    grid += "</div>"
    mx = max(v for _, v in WEEKS)
    trend_html = (
        '<div class="a4-trend">'
        + "".join(
            f'<div><b class="num">{v}</b><i style="height:{pct(v, mx)}%"{LAST if i == len(WEEKS) - 1 else ""}></i><span>{w}</span></div>'
            for i, (w, v) in enumerate(WEEKS)
        )
        + "</div>"
    )
    p2 = (
        '<h2 class="a4-sec">Alat <span>lanjutan</span></h2>'
        + a4_h("Waktu ramai", "peminjaman per jam, WIB")
        + grid
        + '<div class="a4-legend"><span>Sepi</span><i></i><i class="l1"></i><i class="l2"></i><i class="l3"></i><i class="l4"></i><span>Ramai</span></div>'
        + f'<p class="a4-small">{HEAT_HINT}</p>'
        + a4_h("Tren mingguan", "8 minggu terakhir")
        + trend_html
        + f'<p class="a4-small">{TREND_HINT}</p>'
        + a4_h("Unit paling sering dipinjam", "kali pinjam")
        + a4_rank([(n, "", pct(k, 31), k) for n, k in TOP_UNITS])
    )
    gen_rows = "".join(
        f'<tr><td><strong>{y}</strong></td><td class="a4-t__bar">{a4_bar(pct(a, t))}</td><td class="num r">{pct(a, t)}%</td><td class="num r">{a} dari {t}</td></tr>'
        for y, a, t in GEN
    )
    long_rows = "".join(
        f'<tr><td><strong>{n}</strong><small class="num">{nim}</small></td><td>{u}</td><td class="num r">{d}</td></tr>'
        for n, nim, u, d in LONGEST
    )
    p3 = (
        '<h2 class="a4-sec">Peminjam</h2>'
        + a4_kpis(KPI_PEM)
        + '<div class="a4-cols"><section>'
        + a4_h("Peminjam teraktif", "kali pinjam")
        + a4_rank([(n, nim, pct(k, 14), k) for n, nim, k in ACTIVE])
        + "</section><section>"
        + a4_h("Paling sering terlambat", "terlambat dari total")
        + a4_rank([(n, nim, pct(a, b), f"{a} dari {b}") for n, nim, a, b in LATE], True)
        + "</section></div>"
        + a4_h("Keaktifan per angkatan", "mahasiswa di Daftar NIM yang pernah meminjam")
        + '<table class="a4-t"><thead><tr><th>Angkatan</th><th colspan="2">Pernah meminjam</th><th class="r">Mahasiswa</th></tr></thead>'
        + f"<tbody>{gen_rows}</tbody></table>"
        + a4_h("Peminjaman terlama", "batas 1 hari")
        + '<table class="a4-t"><thead><tr><th>Peminjam</th><th>Alat</th><th class="r">Lama</th></tr></thead>'
        + f"<tbody>{long_rows}</tbody></table>"
    )
    return [a4_page(1, 3, p1), a4_page(2, 3, p2), a4_page(3, 3, p3)]


# ======================= output =======================
LOCAL_FIX = "<style>.app,.app-main{height:auto!important;min-height:0!important;overflow:visible!important} *{animation:none!important;transition:none!important}</style>"
FIXED_FIX = "<style>*{animation:none!important;transition:none!important}</style>"
W = {"St": 1360, "PC": 1440, "HP": 390, "A4": 794}
LABEL = {"St": "Station", "PC": "PC", "HP": "HP", "A4": "A4"}


def boards():
    out = {}  # name -> (html, width, fixed height or None, title)
    pdf = '<button type="button" class="ptop__action" aria-label="Unduh laporan PDF">Unduh PDF</button>'
    alat_bar = ("Alat", "8 unit · diperbarui 10.42", "", '<a class="ptop__action" href="#">Tambah</a>')
    for v in ("St", "PC", "HP"):
        var = "st" if v == "St" else "pc"
        fh = {"St": 768, "PC": 900, "HP": 844}[v]
        out[f"{v}Ringkasan"] = (
            lambda var=var: app(var, "ringkasan", ringkasan_body(), back=False, pbar=("Ringkasan", "", "logo")),
            W[v],
            None,
            "Ringkasan, satu item Diambil tanpa izin",
        )
        out[f"{v}Alat"] = (
            lambda var=var: app(var, "alat", alat_body(), pbar=alat_bar),
            W[v],
            None,
            "Alat, unit Diambil tanpa izin",
        )
        out[f"{v}AlatUnit"] = (
            lambda var=var: app(var, "alat", alat_body(), overlay=unit_detail(), pbar=alat_bar),
            W[v],
            fh,
            "Detail unit, klip kamera",
        )
        out[f"{v}Keamanan"] = (
            lambda var=var, v=v: app(
                var,
                "keamanan",
                keamanan_phone() if v == "HP" else keamanan_desktop(),
                back=v != "HP",
                pbar=("Keamanan", "Kamera normal"),
                page_cls="k-page",
            ),
            W[v],
            None,
            "Keamanan, klip Diambil tanpa izin (dibuka dari Lihat klip)",
        )
        for tab in ("alat", "peminjam"):
            if v == "HP":
                f = lambda tab=tab: app(
                    "pc",
                    "analitik",
                    analitik_phone(tab, "HP"),
                    back=False,
                    pbar=("Analitik", "", "", pdf),
                    page_cls="an-page",
                )
            else:
                f = lambda tab=tab, var=var, v=v: app(
                    var, "analitik", analitik_desktop(tab, v), page_cls="an-page"
                )
            out[f"{v}Analitik{tab.capitalize()}"] = (
                f,
                W[v],
                None,
                f"Analitik v2, tab {tab.capitalize()}",
            )
    for i, pg in enumerate(a4_pages_lazy(), 1):
        out[f"A4Laporan{i}"] = (pg, 794, 1123, f"Laporan PDF A4, halaman {i}")
    return out


def a4_pages_lazy():
    return [lambda i=i: a4_pages()[i] for i in range(3)]


def cp(s):  # round 6 copy: Ringkasan -> Home, pindai -> scan
    for a, b in (("memindai", "men-scan"), ("dipindai", "di-scan"), ("pemindaian", "scan"), ("Pindai", "Scan"), ("pindai", "scan")):
        s = s.replace(a, b)
    return re.sub(r"Ringkasan(?! hari ini| periode)", "Home", s)


def main():
    bundle()
    os.makedirs(os.path.join(S, "root/project"), exist_ok=True)
    heights = (
        json.load(open(os.path.join(S, "heights.json")))
        if os.path.exists(os.path.join(S, "heights.json"))
        else {}
    )
    meta = {}
    for name, (fn, w, fixed, title) in boards().items():
        MODE["canvas"] = False
        local = cp(fn())
        fix = FIXED_FIX if fixed else LOCAL_FIX
        open(os.path.join(S, "site", name + ".html"), "w").write(
            '<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Orbit</title>'
            f'<link rel="stylesheet" href="bundle.css">{fix}</head><body>{local}</body></html>'
        )
        MODE["canvas"] = True
        html = cp(fn())
        h = fixed or heights.get(name, 2000)
        prefix = name[:2]
        full_title = cp(f"{LABEL[prefix]} · {title}")
        meta[name] = (w, h, full_title)
        style = (
            ""
            if fixed
            else "\n.app,.app-main{height:auto!important;min-height:0!important;overflow:visible!important}"
        )
        open(os.path.join(S, "root/project", name + ".dc.html"), "w").write(
            f'<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>{full_title}</title>\n<script src="./support.js"></script>\n'
            f'<link rel="stylesheet" href="{CSS_BLOB}">\n</head>\n<body>\n<x-dc>\n<helmet>\n<style>\nbody{{margin:0}}\na{{color:#0a464e}}a:hover{{color:#062f34}}{style}\n</style>\n</helmet>\n'
            f'<div style="width: {w}px; height: {h}px; position: relative; overflow: hidden; transform: translateZ(0)">\n{html}\n</div>\n</x-dc>\n'
            f'<script type="text/x-dc" data-dc-script data-props=\'{{"$preview":{{"width":{w},"height":{h}}}}}\'>\nclass Component extends DCLogic {{\n  renderVals() {{\n    return {{}};\n  }}\n}}\n</script>\n</body>\n</html>\n'
        )
    json.dump(
        meta, open(os.path.join(S, "meta.json"), "w"), indent=1, ensure_ascii=False
    )


if __name__ == "__main__":
    main()
