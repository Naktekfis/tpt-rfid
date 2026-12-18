"""Station (student-facing) final boards, round 2 (2026-12-18 layout, group "station").

Reuses the helpers of ../login/gen.py (credit, rack, session rows, css/asset inlining) and adds
deltas/station.css on top of the login kiosk deltas.
usage: PYTHONPATH=<dir with qrcode> python3 gen.py -> site/*.html + root/project/*.dc.html (if blobs.json has s-bundle.css)
"""

import json
import os
import re

import qrcode

ST = os.path.dirname(os.path.abspath(__file__))
LOGIN = os.path.join(ST, "..", "login", "gen.py")
# shortcut: borrows login/gen.py helpers by exec (minus its main()); copy them here if that file changes shape.
_ns = {"__file__": LOGIN}
exec(open(LOGIN).read().rsplit("\nmain()", 1)[0], _ns)
globals().update({k: v for k, v in _ns.items() if not k.startswith("_") and k not in ("S", "BLOBS", "BOARDS", "MOCK", "brandbar", "assets", "main")})
_bj = os.path.join(ST, "blobs.json")
BLOBS = json.load(open(_bj)) if os.path.exists(_bj) else {}
LBLOBS = json.load(open(os.path.join(ST, "..", "login", "blobs.json")))
BLOBS = {**LBLOBS, **BLOBS}

MOCK = "*{animation:none!important;transition:none!important}\n.board-hp{background:var(--c-surface)}"
ICON_PHONE = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="3" width="10" height="18"/><path d="M11 18h2"/></svg>'
URL = "https://admin.labfabrikasi-itb.my.id/p/q7Rk2fW9xLmT4vZcN8aJ"


def qr_svg(data=URL):
    q = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(data)
    m = q.get_matrix()
    n = len(m)
    d = "".join(
        f"M{x} {y}h1v1h-1z" for y, row in enumerate(m) for x, v in enumerate(row) if v
    )
    return f'<svg viewBox="0 0 {n} {n}" shape-rendering="crispEdges" role="img" aria-label="QR untuk mulai pinjam dengan HP"><path fill="#0b2a2e" d="{d}"/></svg>'


def brandbar(clock="10.42", date=True):
    d = '<span class="brandbar__date">Kamis, 18 Desember</span>' if date else ""
    return f'<div class="brandbar"><span class="brandbar__brand">{ORBIT_L}</span><span class="brandbar__when"><span class="brandbar__clock num">{clock}</span>{d}</span></div>'


def timer_bar(scale):
    return f'<span class="qr-timer__bar"><span style="transform:scaleX({scale})"></span></span>'


ICON_QR = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/>'
    '<rect x="3" y="14" width="7" height="7"/><path d="M14 14h3v3M21 14v1M14 21h3M20 18v3h1"/></svg>'
)

# PN532 board seen from above (header pins left, chip, antenna coil right) with a KTM resting on the coil.
# Static frame = card on the coil + waves (what reduced motion and the canvas show); motion = card settles, waves breathe.
PN532 = (
    '<svg class="reader" viewBox="0 0 320 226" role="img" aria-label="Pembaca kartu: KTM ditempelkan rata di atasnya">'
    # board
    '<rect class="reader__pcb" x="16" y="52" width="176" height="164"/>'
    '<g class="reader__holes"><circle cx="30" cy="66" r="5"/><circle cx="178" cy="66" r="5"/><circle cx="30" cy="202" r="5"/><circle cx="178" cy="202" r="5"/></g>'
    '<g class="reader__pins">'
    + "".join(
        f'<rect x="26" y="{86 + i * 13}" width="8" height="8"/>' for i in range(8)
    )
    + "</g>"
    '<rect class="reader__chip" x="46" y="118" width="24" height="24" transform="rotate(45 58 130)"/>'
    '<path class="reader__trace" d="M34 90h8M34 103h6v15M70 130h14"/>'
    # antenna coil (read area) + target
    '<g class="reader__coil"><rect x="84" y="74" width="96" height="120"/><rect x="92" y="82" width="80" height="104"/><rect x="100" y="90" width="64" height="88"/></g>'
    '<rect class="reader__target" x="112" y="102" width="40" height="64"/>'
    # waves from the read area
    '<g class="reader__waves"><path d="M262 116a40 40 0 0 1 0 70"/><path d="M276 104a58 58 0 0 1 0 94"/><path d="M290 92a76 76 0 0 1 0 118"/></g>'
    # KTM resting on the coil
    '<g class="reader__card">'
    '<rect class="reader__shadow" x="106" y="68" width="150" height="95"/>'
    '<rect class="reader__ktm" x="98" y="60" width="150" height="95"/>'
    '<rect class="reader__band" x="98" y="60" width="150" height="18"/>'
    '<rect class="reader__photo" x="110" y="88" width="28" height="36"/>'
    '<path class="reader__lines" d="M148 94h56M148 106h40M148 118h48"/>'
    '<rect class="reader__chipcard" x="216" y="126" width="20" height="16"/>'
    "</g></svg>"
)


HOME_STEPS = [  # round-5 wording, kept
    ("Tempelkan KTM", "rata di atas pembaca kartu."),
    ("Tahan sebentar", "sampai nama Anda muncul di layar."),
    ("Ambil alat dari rak", "lalu tekan <strong>Selesai</strong>."),
]


def home_steps():
    li = "".join(
        f'<li><span class="num">{i}</span><p><b>{t}</b> {d}</p></li>'
        for i, (t, d) in enumerate(HOME_STEPS, 1)
    )
    return f'<ol class="tap__steps tap__steps--home">{li}</ol>'


# Small tab on the screen's right edge, mid-height: the physical PN532 sits right beside it.
READER_CUE = (
    '<div class="reader-cue" aria-hidden="true"><span class="reader-cue__label">Pembaca kartu</span>'
    '<svg viewBox="0 0 16 16"><path d="M5 3l5 5-5 5"/></svg></div>'
)

# Where the reader is: the station screen with the reader beside it at middle-right.
LOCATOR = (
    '<div class="locator"><svg viewBox="0 0 92 56" aria-hidden="true">'
    '<rect class="locator__screen" x="2" y="2" width="70" height="46"/><path class="locator__stand" d="M37 48v6M27 54h20"/>'
    '<rect class="locator__reader" x="76" y="17" width="14" height="16"/></svg>'
    '<p><b>Pembaca kartu ada di kanan layar</b>setinggi tengah layar, di sebelah rak.</p></div>'
)


def side_home(middle=None):
    if middle is None:
        middle = (
            '<div class="side__text" aria-live="polite"><h1 class="hero">Pinjam alat</h1>'
            '<p class="hero-sub">Tempelkan KTM di reader kartu, di kanan layar.</p></div>'
            + home_steps()
        )
    return (
        '<div class="side">'
        + brandbar()
        + '<div class="side__visual side__hero"><img src="/static/assets/hero_itb.jpg" alt="Kampus Institut Teknologi Bandung" width="1280" height="561"></div>'
        + middle
        + '<dl class="side__faq"><div><dt>Mau Balikin?</dt><dd>Taro aja alatnya di rak. Ga perlu di-tap atau scan ya.</dd></div>'
        "<div><dt>Butuh bantuan?</dt><dd>Minta tolong ke Pak Indra di WS, termasuk buat daftar juga.</dd></div></dl>"
        + credit(True, "side__credit")
        + "</div>"
    )


def rack(tools=TOOLS, notice=""):
    present = sum(m.count("present") for _, m in tools)
    total = sum(len(m) for _, m in tools)
    kinds = ["present", "borrowed"] + (
        ["missing"] if any("missing" in m for _, m in tools) else []
    )
    return (
        '<div class="rack" style="position:relative">'
        '<div class="rack__head"><div><h2>Di rak sekarang</h2>'
        f'<p class="rack__live">{present} dari {total} unit · terbaca langsung</p></div>'
        f'<a class="rack__admin" href="/admin/login">{ICON_LOCK}Admin</a></div>'
        f'<ul class="rack-list" id="rack-list">{rack_list(tools)}</ul>'
        f'<div class="legend" id="rack-legend">{legend(kinds)}<span class="legend__hint">Ketuk alat untuk melihat detail</span></div>'
        '<div class="rack__foot"><button type="button" class="rack__help" id="guide-open"><span class="rack__help-icon" aria-hidden="true">?</span>'
        "<span>Bingung? <strong>Ketuk di sini</strong></span></button>"
        f'<button type="button" class="rack__qr" id="qr-open">{ICON_QR}<span>QR login</span></button></div>'
        f"{notice}</div>"
    )


def home(middle=None, tools=TOOLS, notice=""):
    return station(
        f'<section class="screen screen--idle" data-screen="idle">{side_home(middle)}{rack(tools, notice)}{READER_CUE}</section>'
    )


def st_notice():
    tools = [
        (n, (["missing", "borrowed"] if n == "Multimeter" else m)) for n, m in TOOLS
    ]
    note = (
        '<div class="notice-izin" role="status" aria-live="polite">'
        f'{photo("Multimeter", "sm")}<div><p class="notice-izin__title">Alat diambil tanpa izin</p>'
        '<p class="notice-izin__tool">Multimeter #1 <span class="num" style="font-weight:400;color:var(--c-text-muted)">· 10.42</span></p>'
        '<p class="notice-izin__how">Mau meminjam? Tempelkan KTM atau buka QR login sekarang. Kalau tidak, taruh lagi di rak.</p></div>'
        '<span class="notice-izin__timer" aria-hidden="true" style="transform:scaleX(.62)"></span></div>'
    )
    return home(tools=tools, notice=note)


ICON_REFRESH = '<svg class="refuse__icon" viewBox="0 0 64 64" aria-hidden="true"><rect x="8" y="8" width="20" height="20"/><rect x="36" y="8" width="20" height="20"/><rect x="8" y="36" width="20" height="20"/><path d="M38 46a10 10 0 1 0 3-7"/><path d="M40 33v6h6"/></svg>'
ICON_UNLINK = '<svg class="refuse__icon" viewBox="0 0 64 64" aria-hidden="true"><rect x="12" y="4" width="28" height="52"/><path d="M22 48h8"/><circle cx="46" cy="44" r="13" style="fill:#0a464e"/><path d="M40 38l12 12M52 38L40 50"/></svg>'


def refuse(icon, title, text, alt, back):
    return (
        f'<div class="refuse" role="alert">{icon}<h1>{title}</h1><p>{text}</p><p class="refuse__alt">{alt}</p></div>'
        f'<p class="refuse__back" aria-hidden="true">{timer_bar(0.55)}<span>{back}</span></p>'
    )


# ---------------- QR login (station): steps left, large QR right ----------------
QR_STEPS = [
    ("Buka kamera HP", "Kamera bawaan sudah cukup, tanpa aplikasi lain."),
    ("Scan QR di sebelah kanan", "Arahkan kamera sampai link muncul."),
    ("Ketuk link yang muncul", "Halaman Orbit terbuka di browser HP."),
    (
        "Buka dengan sidik jari, wajah, atau PIN HP",
        "Sesi pinjam langsung mulai di layar ini.",
    ),
]


def qr_side(middle=None):
    if middle is None:
        li = "".join(
            f'<li><span class="num">{i}</span><div><b>{t}</b><small>{d}</small></div></li>'
            for i, (t, d) in enumerate(QR_STEPS, 1)
        )
        middle = (
            '<div class="qrl__head"><h1 class="qr__title">Pinjam dengan HP</h1>'
            '<p class="side__copy">Untuk HP yang sudah terhubung ke Orbit.</p></div>'
            f'<ol class="qrl__steps">{li}</ol>'
            '<p class="qrl__idle">Belum terhubung? Minta tolong ke Pak Indra di WS.<br>Layar kembali ke Home sendiri bila tidak dipakai.</p>'
        )
    return (
        '<div class="side side--narrow">'
        + brandbar(date=False)
        + '<a class="qrl__back" href="/">‹ Kembali</a>'
        + middle
        + "</div>"
    )


def qr_main(scale=0.6, fresh=False):
    tag = '<span class="qrl__new">QR baru</span>' if fresh else ""
    return (
        '<div class="qrl__main"><div class="qrl__stage">'
        '<h2 class="qrl__title">Arahkan kamera HP ke sini</h2>'
        f'<div class="qrl__frame{" is-new" if fresh else ""}"><i></i><i></i><i></i><i></i><div class="qrl__qr">{qr_svg()}</div>{tag}</div>'
        f'<p class="qrl__rotate">{timer_bar(scale)}<span>QR berganti tiap 30 detik dan hanya berlaku sekali.</span></p>'
        "</div></div>"
    )


def qr_screen(middle=None, scale=0.6, fresh=False):
    return station(
        f'<section class="screen screen--session screen--qrl" data-screen="qr">{qr_side(middle)}{qr_main(scale, fresh)}</section>'
    )


def st_qr():
    return qr_screen()


def st_expired():
    return qr_screen(
        refuse(
            ICON_REFRESH,
            "QR sudah berganti",
            "QR yang Anda scan sudah lewat. Scan lagi QR di sebelah kanan.",
            "Atau kembali ke Home dan tempelkan KTM.",
            "Langkah tampil lagi dalam <strong>2</strong> detik",
        ),
        scale=1,
        fresh=True,
    )


def st_unlinked():
    return qr_screen(
        refuse(
            ICON_UNLINK,
            "HP ini belum terhubung",
            "Minta Pak Indra menghubungkan HP Anda di lab. Cukup sekali.",
            "Sementara itu, pinjam dengan KTM di Home.",
            "Kembali ke Home dalam <strong>2</strong> detik",
        ),
    )


def session_side(via_icon, via, copy, bottom):
    return (
        '<div class="side side--narrow">'
        + brandbar(date=False)
        + f'<span class="via">{via_icon}{via}</span>'
        '<div class="stack-xs"><span class="side__name">Rizky Pratama</span><span class="side__nim num">13321045</span></div>'
        f'<p class="side__copy">{copy}</p><div class="side__bottom">{bottom}</div></div>'
    )


SESSION_TAKEN = [  # a long session: 6 units, so the list scrolls and the rack stays in view
    ("Multimeter", "10.38"), ("Multimeter", "10.38"), ("Obeng", "10.39"),
    ("Solder", "10.40"), ("Tang clipper", "10.41"), ("Tang skun", "10.41"),
]


def st_session():
    taken = {"Multimeter": ["borrowed", "borrowed"], "Obeng": ["borrowed"], "Solder": ["borrowed"],
             "Tang clipper": ["borrowed", "present"], "Tang skun": ["borrowed"]}
    marks = [taken.get(n, m) for n, m in TOOLS]
    present = sum(m.count("present") for m in marks)
    total = sum(len(m) for m in marks)
    grid = "".join(
        f'<li class="rack-tile">{photo(n, "md")}<div class="rack-tile__name">{n}</div>{units(n, taken.get(n, m), True)}</li>'
        for n, m in TOOLS
    )
    side = session_side(
        ICON_PHONE,
        "Sesi HP",
        "Ambil alat dari rak. Setiap alat yang Anda ambil langsung tercatat di sini.",
        '<p class="side__countdown num">Sesi selesai otomatis dalam <strong>0.48</strong></p>'
        '<button type="button" class="btn btn--on-dark btn--lg btn--block">Selesai</button>'
        '<button type="button" class="btn btn--on-dark-secondary btn--block">Bukan saya</button>',
    )
    rows = "".join(txn(n, DUE, t).replace(f">{n}</div>", f">{n}{u}</div>", 1) for (n, t), u in zip(SESSION_TAKEN, [" #1", " #2", "", "", " #1", ""]))
    main = (
        '<div class="session-main"><div class="taken" aria-live="polite">'
        f'<div class="taken__head"><h1 class="txn-group__title">Anda pinjam</h1><span class="taken__count num">{len(SESSION_TAKEN)} alat</span></div>'
        f'<div class="taken__scroll"><ul class="txn-list">{rows}</ul></div>'
        '<p class="taken__more" aria-hidden="true">Geser ke bawah untuk melihat semua</p></div>'
        '<div class="rack-grid-wrap"><div class="section-head section-head--sm"><h2>Di rak sekarang</h2>'
        f'<span class="section-head__meta">{present} dari {total} unit</span></div>'
        f'<ul class="rack-grid">{grid}</ul><div class="session-foot">'
        '<p class="loan-note"><strong>Pinjaman berlaku 24 jam.</strong><span>Kembalikan dengan menaruh alat di raknya.</span></p>'
        f'<div class="legend">{legend(["present", "borrowed"])}</div></div></div></div>'
    )
    return station(
        f'<section class="screen screen--session" data-screen="session">{side}{main}</section>'
    )


def st_summary():
    side = session_side(
        ICON_PHONE,
        "Sesi HP",
        "Peminjaman Anda sudah tercatat. Pengingat dikirim ke email ITB Anda.",
        '<p class="side__countdown num">Kembali ke Home dalam <strong>6</strong> detik</p>',
    )
    main = (
        '<div class="summary-main" aria-live="polite"><h1 class="txn-group__title">Selesai. Terima kasih, Rizky.</h1>'
        '<ul class="txn-list">'
        + txn("Multimeter", DUE, "10.41")
        + txn("Obeng", DUE, "10.41")
        + "</ul>"
        '<p class="back-note"><strong>Mengembalikan:</strong><span>taruh alat di rak dalam 24 jam. Tidak perlu tap atau scan.</span></p></div>'
    )
    return station(
        f'<section class="screen screen--session" data-screen="summary">{side}{main}</section>'
    )


def way(title, sub, steps, main=False):
    li = "".join(f"<li><span>{i}</span><p>{s}</p></li>" for i, s in enumerate(steps, 1))
    return f'<section class="guide__way{" guide__way--main" if main else ""}"><h3>{title}<small>{sub}</small></h3><ol>{li}</ol></section>'


def st_guide():
    side = (
        '<div class="side side--narrow">'
        + brandbar(date=False)
        + '<p class="eyebrow">Cara pakai</p><h1 class="qr__title">Pinjam alat di station</h1>'
        '<p class="side__copy">Tempelkan KTM, atau ketuk QR login di Home, kapan saja untuk langsung mulai pinjam.</p>'
        f'<div class="guide-reader">{PN532}{LOCATOR}</div>'
        '<div class="side__bottom"><p class="side__countdown num">Kembali ke Home dalam <strong>60 detik</strong></p>'
        '<button type="button" class="btn btn--on-dark-secondary btn--lg btn--block">Tutup</button></div></div>'
    )
    faq = [
        (
            "Belum terdaftar atau HP belum terhubung?",
            "Minta tolong ke Pak Indra di WS. Pendaftaran dan menghubungkan HP cukup sekali.",
        ),
        (
            "Berapa lama boleh pinjam?",
            "24 jam. Email pengingat dikirim saat batas tiba dan sehari setelahnya.",
        ),
        (
            "Kenapa station berbunyi?",
            "Ada alat diambil tanpa sesi. Alat itu tercatat Diambil tanpa izin, lengkap dengan klip kamera. Mulai sesi dengan KTM atau QR login, atau taruh lagi di rak.",
        ),
        (
            "Ganti HP?",
            "Passkey ikut akun Google atau iCloud di HP baru, jadi biasanya langsung bisa dipakai. Kalau tidak, minta Pak Indra menghubungkan ulang.",
        ),
    ]
    dl = "".join(f"<div><dt>{q}</dt><dd>{a}</dd></div>" for q, a in faq)
    main = (
        '<div class="guide"><div class="guide__ways">'
        + way(
            "Pinjam",
            "pakai KTM",
            [
                "Tempelkan KTM sampai nama Anda muncul.",
                "Ambil alat dari rak.",
                "Tekan <strong>Selesai</strong>.",
            ],
            True,
        )
        + way(
            "Pinjam",
            "pakai HP yang terhubung",
            [
                "Ketuk <strong>QR login</strong> di Home, lalu scan QR dengan kamera HP.",
                "Ketuk link, lalu buka dengan sidik jari, wajah, atau PIN HP.",
                "Ambil alat, tekan <strong>Selesai</strong>.",
            ],
            True,
        )
        + way(
            "Kembalikan",
            "tanpa login",
            [
                "Taruh alat di raknya.",
                "Status berubah sendiri dalam beberapa detik.",
                "Tidak perlu tap atau scan.",
            ],
        )
        + f'</div><div><h2>Pertanyaan umum</h2><dl class="guide__faq">{dl}</dl></div></div>'
    )
    return station(
        f'<section class="screen screen--session screen--guide" data-screen="guide">{side}{main}</section>'
    )


# ---------------- student phone pages (/p/<token>) ----------------
# One grid for the whole set (viewBox 320x170): phone left (x 32-96), link on y 85, target right (x 192-288,
# top y 44), status badge 34x34 on the target's top-right corner. Stroke 3, square caps everywhere;
# cream = things, gold = link + result, muted teal = failed link / missing target.
CREAM, GOLD, MUTED, INNER, INK = "#f2ead3", "#eeb23a", "#6f9599", "#2a5f66", "#0a464e"
A = 'fill="none" stroke-width="3" stroke-linecap="square"'
PHONE = (
    f'<rect x="32" y="26" width="64" height="118" {A} stroke="{CREAM}"/><path d="M56 132h16" {A} stroke="{CREAM}"/>'
    f'<rect x="44" y="64" width="40" height="40" fill="{INNER}"/>'
    f'<path d="M49 69h10v10h-10zM69 69h10v10h-10zM49 89h10v10h-10zM70 90h7v7h-7z" fill="{CREAM}"/>'
)
LINK_OK = f'<path d="M108 85h72" {A} stroke="{GOLD}"/>'
LINK_WAIT = f'<path d="M108 85h72" {A} stroke="{MUTED}" stroke-dasharray="6 8"/>'
LINK_BROKEN = f'<path d="M108 85h24M156 85h24M136 76l8 18M148 76l4 9" {A} stroke="{MUTED}"/>'
SCREEN = (
    f'<rect x="192" y="44" width="96" height="66" {A} stroke="{CREAM}"/><path d="M240 110v12M224 122h32" {A} stroke="{CREAM}"/>'
)
NAME = f'<rect x="204" y="58" width="22" height="28" fill="{INNER}"/><path d="M236 62h38M236 74h26M236 86h32" stroke="#a9bfbf" stroke-width="4"/>'
CARD = f'<rect x="192" y="44" width="96" height="66" {A} stroke="{CREAM}"/>'
BADGE = '<rect x="271" y="27" width="34" height="34" '
OK = f'<g class="art-ok">{BADGE}fill="{GOLD}"/><path d="M280 44l6 6 11-11" fill="none" stroke="{INK}" stroke-width="3.5" stroke-linecap="square"/></g>'
REFRESH = f'<g class="art-ok">{BADGE}fill="{INK}" stroke="{GOLD}" stroke-width="3"/><path d="M281 47a7 7 0 1 0 2-7M281 35v6h6" {A} stroke="{GOLD}"/></g>'
CROSS = f'<g class="art-ok">{BADGE}fill="{INK}" stroke="{GOLD}" stroke-width="3"/><path d="M282 38l12 12M294 38l-12 12" {A} stroke="{GOLD}"/></g>'
ART = {  # all four share PHONE + one link + one target + one badge, centred via translate
    "mulai": PHONE + LINK_OK + SCREEN + NAME + OK,  # phone -> station shows your name
    "tertaut": PHONE + LINK_OK + CARD + NAME + OK,  # phone joined to your account
    "kedaluwarsa": PHONE + LINK_WAIT + SCREEN
    + f'<g fill="{CREAM}" opacity=".45"><rect x="216" y="54" width="14" height="14"/><rect x="250" y="54" width="14" height="14"/><rect x="216" y="86" width="14" height="14"/><rect x="236" y="72" width="8" height="8"/></g>'
    + REFRESH,  # the QR on the station moved on
    "belum": PHONE + LINK_BROKEN
    + f'<rect x="192" y="44" width="96" height="66" {A} stroke="{MUTED}" stroke-dasharray="6 6"/>'
    + f'<path d="M226 64a14 14 0 1 1 18 13v7M244 98v1" {A} stroke="{MUTED}"/>'
    + CROSS,  # no account on this phone yet
}


def hp(art, tag, title, lead, extra=""):
    return (
        '<main class="hp">'
        f'<div class="hp__stage">{ORBIT_L}<svg class="hp__art" viewBox="0 0 320 170" aria-hidden="true"><g transform="translate(-8 0)">{ART[art]}</g></svg></div>'
        f'<div class="hp__body">{tag}<h1>{title}</h1><p class="hp__lead">{lead}</p>{extra}'
        '<p class="hp__close">Halaman ini boleh ditutup.</p>'
        + credit(False)
        + "</div></main>"
    )


WHO = '<div class="hp__who"><strong>Rizky Pratama</strong><span>13321045 · Teknik Fisika</span></div>'


def hp_mulai():
    steps = '<ol class="hp__steps"><li><span>1</span><p>Ambil alat dari rak.</p></li><li><span>2</span><p>Tekan <strong>Selesai</strong> di layar station.</p></li></ol>'
    return hp(
        "mulai",
        '<span class="hp__tag hp__tag--ok">Sesi HP · 10.42</span>',
        "Sesi dimulai, lanjut di station",
        "Anda masuk dengan passkey. Nama Anda sudah tampil di layar station.",
        WHO + steps,
    )


def hp_tertaut():
    return hp(
        "tertaut",
        '<span class="hp__tag hp__tag--ok">HP terhubung</span>',
        "HP terhubung ke akun Anda",
        "Passkey Orbit tersimpan di HP ini. Mulai sekarang, ketuk QR login di station, scan QR-nya, lalu masuk dengan sidik jari, wajah, atau PIN HP.",
        WHO,
    )


def hp_expired():
    return hp(
        "kedaluwarsa",
        '<span class="hp__tag hp__tag--warn">QR tidak berlaku</span>',
        "QR sudah berganti",
        "QR login di station berganti tiap 30 detik. Scan lagi QR yang sedang tampil di layar station.",
    )


def hp_unlinked():
    extra = '<ol class="hp__steps"><li><span>1</span><p>Minta tolong ke Pak Indra di WS.</p></li><li><span>2</span><p>Scan QR <strong>Hubungkan HP</strong> yang ia tunjukkan, lalu buat passkey.</p></li></ol>'
    return hp(
        "belum",
        '<span class="hp__tag hp__tag--warn">Belum terhubung</span>',
        "HP ini belum terhubung",
        "Belum ada passkey Orbit di HP ini. Sementara itu, Anda tetap bisa pinjam dengan KTM.",
        extra + '<p class="hp__lead hp__lead--sm">HP tanpa kunci layar (PIN, pola, atau sidik jari) perlu mengaturnya dulu di Pengaturan HP.</p>',
    )


SHEET_CSS = '''
.board-hp{position:relative}
.os-scrim{position:absolute;inset:0;background:rgba(0,0,0,.45)}
.os-sheet{position:absolute;left:0;right:0;bottom:0;background:#fff;color:#1d2626;padding:20px 20px 28px;border-radius:20px 20px 0 0;font-family:Roboto,Arial,sans-serif;display:flex;flex-direction:column;gap:12px;align-items:center;text-align:center}
.os-sheet__grab{width:36px;height:4px;background:#c9d0d0;border-radius:2px}
.os-sheet__key{width:44px;height:44px;border-radius:50%;background:#e8eeee;display:grid;place-items:center}
.os-sheet h2{margin:0;font:500 19px/1.3 Roboto,Arial,sans-serif;color:#1d2626}
.os-sheet p{margin:0;font-size:14px;line-height:1.45;color:#4a5757}
.os-sheet__acct{width:100%;border:1px solid #d5dcdc;border-radius:10px;padding:10px 12px;text-align:left;font-size:14px}
.os-sheet__acct small{display:block;color:#6a7777;font-size:12px}
.os-sheet__fp{width:64px;height:64px;border-radius:50%;border:2px solid #4a6f73;display:grid;place-items:center}
.os-sheet__row{display:flex;gap:12px;width:100%;justify-content:flex-end;font-size:14px;font-weight:500;color:#2b6a72}
.hp__lead--sm{font-size:.9375rem;margin-top:var(--sp-3)}
'''
MOCK += SHEET_CSS
KEY = '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="#2b6a72" stroke-width="2" aria-hidden="true"><circle cx="8" cy="12" r="4"/><path d="M12 12h9M18 12v4"/></svg>'
FP = '<svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="#2b6a72" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M5 10a7 7 0 0 1 14 0M8 20c1-2 1-4 1-6a3 3 0 0 1 6 0c0 3 1 5 2 6M12 12v3c0 2-.5 4-1.5 6M5 14c0-1.5 0-2.5.5-4"/></svg>'


def sheet(title, body, acct, fp, ok):
    f = f'<div class="os-sheet__fp">{FP}</div><p>Sentuh sensor sidik jari, atau lihat ke kamera, atau masukkan PIN HP.</p>' if fp else ""
    return (
        '<div class="os-scrim" aria-hidden="true"></div><div class="os-sheet" role="dialog">'
        f'<span class="os-sheet__grab"></span><span class="os-sheet__key">{KEY}</span><h2>{title}</h2><p>{body}</p>'
        f'<div class="os-sheet__acct">{acct}<small>Passkey disimpan di akun Google atau iCloud Anda</small></div>{f}'
        f'<div class="os-sheet__row"><span>Batal</span>{"" if fp else "<span>" + ok + "</span>"}</div></div>'
    )


def hp_passkey_buat():
    return hp(
        "tertaut",
        '<span class="hp__tag hp__tag--warn">Hubungkan HP</span>',
        "Hubungkan HP ke akun Anda",
        "Buat passkey Orbit di HP ini.",
        WHO,
    ) + sheet("Buat passkey untuk admin.labfabrikasi-itb.my.id?", "Passkey ini dipakai untuk masuk ke Orbit dengan sidik jari, wajah, atau PIN HP. Orbit tidak menerima data sidik jari atau wajah Anda.", "Rizky Pratama", False, "Lanjutkan")


def hp_passkey_pakai():
    return hp(
        "mulai",
        '<span class="hp__tag hp__tag--ok">Sesi HP</span>',
        "Masuk untuk pinjam",
        "Konfirmasi dengan passkey Orbit agar sesi pinjam dimulai di station.",
    ) + sheet("Gunakan passkey untuk admin.labfabrikasi-itb.my.id?", "Konfirmasi bahwa ini Anda untuk melanjutkan.", "Rizky Pratama", True, "")


BOARDS = [  # name, w, h, title, fn
    ("R2StHome", 1360, 768, "Station · Home (siaga): pinjam dengan KTM", lambda: home()),
    ("R2StQRLogin", 1360, 768, "Station · QR login (pinjam dengan HP)", st_qr),
    ("R2StGuide", 1360, 768, "Station · Cara pakai", st_guide),
    ("R2StSesi", 1360, 768, "Station · Sesi HP, 6 alat (daftar bergulir)", st_session),
    ("R2StSesiSelesai", 1360, 768, "Station · Sesi HP selesai", st_summary),
    ("R2StTanpaIzin", 1360, 768, "Station · Alat diambil tanpa izin", st_notice),
    (
        "R2StQRKedaluwarsa",
        1360,
        768,
        "Station · QR login: QR sudah berganti (4 detik)",
        st_expired,
    ),
    ("R2StHPBelum", 1360, 768, "Station · QR login: HP belum terhubung (4 detik)", st_unlinked),
    ("R2HPSesiMulai", 390, 844, "HP mahasiswa · Sesi dimulai", hp_mulai),
    ("R2HPTertaut", 390, 844, "HP mahasiswa · HP terhubung", hp_tertaut),
    ("R2HPKedaluwarsa", 390, 844, "HP mahasiswa · QR sudah berganti", hp_expired),
    ("R2HPBelumTertaut", 390, 880, "HP mahasiswa · HP belum terhubung", hp_unlinked),
    ("R2HPPasskeyBuat", 390, 844, "HP mahasiswa · Buat passkey (lembar sistem)", hp_passkey_buat),
    ("R2HPPasskeyPakai", 390, 844, "HP mahasiswa · Gunakan passkey (lembar sistem)", hp_passkey_pakai),
]


def assets(html, local):
    def sub(m):
        path = m.group(1).split("?")[0]
        return (
            REPO + path[len("/static/") :] if local else BLOBS[os.path.basename(path)]
        )

    return re.sub(r'(/static/[^"\')\s]+)', sub, html)


def main():
    for d in ("site", "root/project"):
        os.makedirs(os.path.join(ST, d), exist_ok=True)
    ld = os.path.join(ST, "..", "login", "deltas")
    files = [
        "tokens.css",
        "ui.css",
        "kiosk.css",
        os.path.join(ld, "ui.css"),
        os.path.join(ld, "kiosk.css"),
        os.path.join(ST, "deltas", "station.css"),
    ]
    globals()["BLOBS"] = BLOBS
    open(os.path.join(ST, "site/s.css"), "w").write(css(files, True))
    open(os.path.join(ST, "s-bundle.css"), "w").write(css(files, False))
    for name, w, h, title, fn in BOARDS:
        body = fn()
        phone = name.startswith("R2HP")
        cls = "board-hp" if phone else "on-kiosk"
        wrap = (
            f'<div class="{cls}" style="width: {w}px; height: {h}px; overflow: hidden">'
        )
        open(os.path.join(ST, "site", name + ".html"), "w").write(
            '<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Orbit</title>'
            f'<link rel="stylesheet" href="s.css"><style>body{{margin:0}}{MOCK}</style></head><body>{wrap}{assets(body, True)}</div>{MEASURE}</body></html>'
        )
        if "s-bundle.css" not in BLOBS:
            continue
        open(os.path.join(ST, "root/project", name + ".dc.html"), "w").write(
            f'<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n<script src="./support.js"></script>\n'
            f'<link rel="stylesheet" href="{BLOBS["s-bundle.css"]}">\n</head>\n<body>\n<x-dc>\n<helmet>\n<style>\nbody{{margin:0}}\n{MOCK}\n</style>\n</helmet>\n'
            f"{wrap}\n{assets(body, False)}\n</div>\n</x-dc>\n"
            f'<script type="text/x-dc" data-dc-script data-props=\'{{"$preview":{{"width":{w},"height":{h}}}}}\'>\nclass Component extends DCLogic {{\n  renderVals() {{\n    return {{}};\n  }}\n}}\n</script>\n</body>\n</html>\n'
        )


main()
