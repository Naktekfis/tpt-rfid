"""Login / station / credit mockups (2026-12-18 layout round, group "login").

Real CSS (static/css) + the proposed deltas in deltas/*.css; markup follows templates/kiosk.html,
admin_login.html, _brand.html and the server-rendered Ringkasan (dom/ringkasan-rm.html from render.py).
usage: python3 gen.py            -> site/*.html (local preview) + root/project/*.dc.html (if blobs.json exists)
"""

import json
import os
import re

S = os.path.dirname(os.path.abspath(__file__))
REPO = "/home/ahmad/tpt-rfid/static/"
FONTS = {  # local font -> blob already on the canvas
    "Poppins-Light.woff2": "/_blob/1a266d2a425c2c99d956c3a8b370239f",
    "Poppins-Regular.woff2": "/_blob/7c062e9f1b060ea50fd17e92517fc2b1",
    "Poppins-SemiBold.woff2": "/_blob/4c11ad784cf94325d4b8221fed5ab1ee",
    "Poppins-Bold.woff2": "/_blob/ec23770e03afccbc1b0eaa7593542681",
}
_bj = os.path.join(S, "blobs.json")
BLOBS = json.load(open(_bj)) if os.path.exists(_bj) else {}
NB = "\u00a0"
MEASURE = '<script>addEventListener("load",()=>document.body.setAttribute("data-h",Math.ceil(document.body.firstElementChild.getBoundingClientRect().height)))</script>'

# Board-only CSS (not part of the app deltas): static states, tall phone boards.
MOCK = """
*{animation:none!important;transition:none!important}
.board-pc .app,.board-pc .app-main,.board-hp .app,.board-hp .app-main{height:auto!important;min-height:0!important;overflow:visible!important}
.board-hp .page.login{min-height:844px}
.spec{padding:40px;background:#fff;font-family:var(--font-sans);color:var(--c-ink)}
.spec h1{font-size:26px;margin:0 0 6px}.spec>p{margin:0 0 28px;color:var(--c-text-muted)}
.spec__grid{display:grid;grid-template-columns:1.1fr 1.1fr 360px;gap:32px;align-items:start}
.spec__cell{display:flex;flex-direction:column;gap:12px}
.spec__cell h2{font-size:15px;margin:0}.spec__cell p{margin:0;font-size:13px;color:var(--c-text-muted);line-height:1.45}
.spec__dark{padding:24px 32px;background:var(--c-dark)}.spec__light{padding:24px 32px;border:1px solid var(--c-hairline)}
.spec__phone{width:360px;box-sizing:border-box;padding:20px 16px;border:1px solid var(--c-hairline)}
.spec__phone .credit{font-size:13px;gap:8px}.spec__phone .credit__row img{height:28px}
.spec__dim{font-size:12px;color:var(--c-warn);font-variant-numeric:tabular-nums}
"""

ORBIT_L = '<img class="orbit" src="/static/assets/orbit-light.svg" alt="Orbit" width="246" height="73">'
ORBIT_D = '<img class="orbit" src="/static/assets/orbit.svg" alt="Orbit" width="246" height="73">'
ICON_QR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2zM18 14h2v2h-2zM14 18h2v2h-2z"/></svg>'
ICON_CARD = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="6" width="18" height="12"/><path d="M7 10h4v4H7z"/></svg>'
ICON_LOCK = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="11" width="14" height="9"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>'
ICON_FACE = '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M4 12V4h8M28 4h8v8M36 28v8h-8M12 36H4v-8"/><circle cx="20" cy="18" r="6"/><path d="M11 31c2-4 5.5-6 9-6s7 2 9 6"/></svg>'


def credit(dark=True, cls=""):
    """New credit structure (templates/_brand.html credit())."""
    itb = "Logo_ITB_white.png" if dark else "Logo_Institut_Teknologi_Bandung.png"
    tf = "Logo_Teknik_Fisika_white.png" if dark else "Logo_Teknik_Fisika_wide.jpg"
    return (
        f'<div class="credit{" credit--dark" if dark else ""}{" " + cls if cls else ""}">'
        '<div class="credit__head"><span class="credit__label">Developed with</span><span class="credit__rule" aria-hidden="true"></span></div>'
        '<div class="credit__row">'
        f'<img src="/static/assets/{itb}" alt="Institut Teknologi Bandung" width="32" height="32">'
        '<span class="credit__sep" aria-hidden="true"></span>'
        f'<img src="/static/assets/{tf}" alt="Teknik Fisika ITB" width="57" height="32">'
        '<span class="credit__name"><strong>Lab Fabrikasi</strong><span>TF ITB</span></span>'
        "</div></div>"
    )


# ---------------- station: rack data (tool types as on the Jetson) ----------------
TOOLS = [  # name, marks
    ("Solder", ["present"]),
    ("Multimeter", ["present", "borrowed"]),
    ("Obeng", ["present"]),
    ("Tang clipper", ["present", "present"]),
    ("Tang potong", ["borrowed"]),
    ("Tang skun", ["present"]),
]
LABEL = {
    "present": "di rak",
    "borrowed": "dipinjam",
    "missing": "diambil tanpa izin",
    "unknown": "belum terbaca",
}


def initials(n):
    w = n.split()
    return (w[0][:2] if len(w) == 1 else w[0][0] + w[1][0]).upper()


def photo(name, size):
    return f'<div class="tool-photo tool-photo--{size}"><span class="tool-photo__initials" aria-hidden="true">{initials(name)}</span></div>'


def units(name, marks, small=False):
    s = "".join(
        f'<span class="unit-mark unit-mark--{m}" role="img" aria-label="{name}: {LABEL[m]}" title="{name}: {LABEL[m]}"></span>'
        for m in marks
    )
    return f'<div class="units{" units--sm" if small else ""}">{s}</div>'


def rack_list(tools):
    out = []
    for name, marks in tools:
        p = marks.count("present")
        miss = marks.count("missing")
        cnt = f"{p} dari {len(marks)}" + (
            f" · {miss} tanpa izin" if miss else ""
        )
        cls = " count--danger" if miss else ""
        empty = " is-empty" if p == 0 else ""
        out.append(
            f'<li><button type="button" class="rack-item rack-item--btn{empty}" aria-haspopup="dialog">{photo(name, "sm")}'
            f'<span class="rack-item__text"><span class="rack-item__name">{name}</span>{units(name, marks)}<span class="count{cls}">{cnt}</span></span></button></li>'
        )
    return "".join(out)


def legend(kinds):
    return "".join(
        f'<span class="legend__item"><span class="unit-mark unit-mark--{k}" aria-hidden="true"></span>{LABEL[k]}</span>'
        for k in kinds
    )


def brandbar(clock="10.42", date=True):
    d = f'<span class="brandbar__date">Kamis, 18 Desember</span>' if date else ""
    return f'<div class="brandbar"><span class="brandbar__brand">{ORBIT_L}</span><span class="brandbar__when"><span class="brandbar__clock num">{clock}</span>{d}</span></div>'


def station(inner, overlay=""):
    return f'<div class="app"><div id="banners"></div><main class="app-main"><div class="kiosk" data-state="idle">{inner}</div></main></div>{overlay}'


def st_home(tools=TOOLS, notice=False):
    present = sum(m.count("present") for _, m in tools)
    total = sum(len(m) for _, m in tools)
    used = ["present", "borrowed"] + (["missing"] if notice else [])
    note = ""
    if notice:
        note = (
            '<div class="notice-izin" role="status" aria-live="polite">'
            f'{photo("Multimeter", "sm")}<div><p class="notice-izin__title">Alat diambil tanpa izin</p>'
            '<p class="notice-izin__tool">Multimeter #1 <span class="num" style="font-weight:400;color:var(--c-text-muted)">· 10.42</span></p>'
            '<p class="notice-izin__how">Mau meminjam? Tempelkan KTM sekarang. Kalau tidak, taruh lagi di rak.</p></div>'
            '<span class="notice-izin__timer" aria-hidden="true" style="transform:scaleX(.62)"></span></div>'
        )
    side = (
        '<div class="side">'
        + brandbar()
        + '<div class="side__visual side__hero"><img src="/static/assets/hero_itb.jpg" alt="Kampus Institut Teknologi Bandung" width="1280" height="561"></div>'
        '<div class="side__text" aria-live="polite">'
        '<h1 class="hero">Pinjam alat? Tempelkan KTM.</h1>'
        '<p class="hero-sub">Tunggu nama Anda muncul, lalu ambil alat dari rak.</p>'
        f'<button type="button" class="btn btn--on-dark-secondary btn--lg side__qr" id="qr-open">{ICON_QR}QR login <span>tanpa KTM</span></button>'
        "</div>"
        '<dl class="side__how">'
        "<div><dt>Pinjam</dt><dd>Tempelkan KTM, ambil alat, tekan Selesai.</dd></div>"
        "<div><dt>Kembalikan</dt><dd>Taruh alat di rak, tanpa tap KTM.</dd></div>"
        "</dl>" + credit(True, "side__credit") + "</div>"
    )
    rack = (
        '<div class="rack" style="position:relative">'
        '<div class="rack__head"><div><h2>Di rak sekarang</h2>'
        f'<p class="rack__live">{present} dari {total} unit · terbaca langsung</p></div>'
        f'<a class="rack__admin" href="/admin/login">{ICON_LOCK}Admin</a></div>'
        f'<ul class="rack-list" id="rack-list">{rack_list(tools)}</ul>'
        f'<div class="legend" id="rack-legend">{legend(used)}</div>'
        '<div class="rack__foot"><span class="rack__hint"><strong>Ketuk alat untuk melihat detail</strong><span>Pinjaman berlaku 1 hari</span></span></div>'
        f"{note}</div>"
    )
    return station(
        f'<section class="screen screen--idle" data-screen="idle unknown_card">{side}{rack}</section>'
    )


def st_notice():
    tools = [
        (n, (["missing", "borrowed"] if n == "Multimeter" else m)) for n, m in TOOLS
    ]
    return st_home(tools, notice=True)


def txn(name, meta, time, due=True):
    return (
        f'<li class="txn">{photo(name, "lg")}<div class="txn__text"><div class="txn__name">{name}</div>'
        f'<div class="txn__meta">{meta}</div></div><span class="txn__time num">{time}</span></li>'
    )


DUE = f'Kembalikan paling lambat <span class="txn__due">Jumat 19{NB}Des, 10.41</span>'


def st_session():
    taken = {"Multimeter": ["borrowed", "borrowed"], "Obeng": ["borrowed"]}
    grid = "".join(
        f'<li class="rack-tile">{photo(n, "md")}<div class="rack-tile__name">{n}</div>{units(n, taken.get(n, m), True)}</li>'
        for n, m in TOOLS
    )
    side = (
        '<div class="side side--narrow">'
        + brandbar(date=False)
        + f'<span class="via">{ICON_CARD}Sesi KTM</span>'
        '<div class="stack-xs"><span class="side__name">Rizky Pratama</span><span class="side__nim num">13321045</span></div>'
        '<p class="side__copy">Ambil alat dari rak. Setiap alat yang Anda ambil langsung tercatat di sini.</p>'
        '<div class="side__bottom"><p class="side__countdown num">Sesi selesai otomatis dalam <strong>0.48</strong></p>'
        '<button type="button" class="btn btn--on-dark btn--lg btn--block">Selesai</button>'
        '<button type="button" class="btn btn--on-dark-secondary btn--block">Bukan saya</button></div></div>'
    )
    main = (
        '<div class="session-main"><div class="session-lists" aria-live="polite">'
        '<h1 class="txn-group__title">Anda pinjam</h1><ul class="txn-list">'
        + txn("Multimeter", DUE, "10.41")
        + txn("Obeng", DUE, "10.41")
        + '</ul></div><div class="rack-grid-wrap"><div class="section-head section-head--sm"><h2>Di rak</h2>'
        '<span class="section-head__meta">4 dari 8 unit</span></div>'
        f'<ul class="rack-grid">{grid}</ul><div class="session-foot"><div class="legend">{legend(["present", "borrowed"])}</div></div></div></div>'
    )
    return station(
        f'<section class="screen screen--session" data-screen="session summary">{side}{main}</section>'
    )


def st_summary():
    side = (
        '<div class="side side--narrow">'
        + brandbar(date=False)
        + f'<span class="via">{ICON_QR}Sesi QR</span>'
        '<div class="stack-xs"><span class="side__name">Rizky Pratama</span><span class="side__nim num">13321045</span></div>'
        '<p class="side__copy">Peminjaman Anda sudah tercatat. Pengingat dikirim ke email ITB Anda.</p>'
        '<div class="side__bottom"><p class="side__countdown num">Kembali ke Home dalam <strong>6</strong> detik</p></div></div>'
    )
    main = (
        '<div class="summary-main" aria-live="polite"><h1 class="txn-group__title">Selesai. Terima kasih, Rizky.</h1>'
        '<ul class="txn-list">'
        + txn("Multimeter", DUE, "10.41")
        + txn("Obeng", DUE, "10.41")
        + "</ul>"
        '<p class="back-note"><strong>Mengembalikan:</strong><span>taruh alat di rak sebelum batas waktu. Tidak perlu tap KTM.</span></p></div>'
    )
    return station(
        f'<section class="screen screen--session" data-screen="summary">{side}{main}</section>'
    )


# ---------------- login ----------------
def pin(n=0, nxt=True, kiosk=False):
    cells = "".join(
        f'<span class="pin__cell{" is-on" if i < n else ""}{" is-next" if nxt and i == n else ""}" aria-hidden="true"></span>'
        for i in range(6)
    )
    if kiosk:
        inp = '<input class="pin__input" id="pin" name="pin" type="password" inputmode="none" maxlength="6" autocomplete="off" readonly aria-haspopup="true" aria-expanded="false" aria-describedby="pin-hint pin-error">'
    else:
        inp = '<input class="pin__input" id="pin" name="pin" type="password" inputmode="numeric" pattern="[0-9]*" maxlength="6" autocomplete="current-password" aria-describedby="pin-error">'
    return f'<div class="pin">{inp}{cells}</div>'


def hero_aside(kiosk=False):
    clock = '<span class="login__clock num">10.42</span>' if kiosk else ""
    return (
        f'<aside class="login__hero"><div class="login__top"><div class="brandbar__brand">{ORBIT_L}</div>{clock}</div>'
        '<div class="login__photo" role="img" aria-label="Kampus Institut Teknologi Bandung"></div>'
        '<div class="login__line"><p class="hero">Kelola peminjaman alat</p>'
        '<p class="hero-sub">Pantau rak, peminjam, dan riwayat peminjaman Lab Fabrikasi.</p></div>'
        + credit(True, "login__credit")
        + "</aside>"
    )


def login_remote(typed=0):
    form = (
        '<form class="login-form" id="login-form" autocomplete="on" novalidate>'
        '<label class="field__label" for="pin">PIN admin</label>'
        + pin(typed)
        + '<p class="form-error" id="pin-error" role="alert"></p>'
        '<button type="submit" class="btn btn--primary btn--lg" id="login-btn">Masuk</button></form>'
    )
    panel = (
        '<div class="login__panel"><div class="login__head"><h1>Mode Admin</h1>'
        "<p>Masukkan PIN 6 angka untuk mengelola alat dan peminjam.</p></div>"
        + form
        + "</div>"
    )
    page = f'<div class="page login">{hero_aside()}{panel}<div class="login__foot">{credit(False)}</div></div>'
    return f'<div class="app"><div id="banners"></div><main class="app-main">{page}</main></div>'


def login_station(typing=False):
    """Station Mode Admin. typing=False: face only, laid out like PCLogin. typing=True: after 3 failed face tries, PIN pad."""
    back = '<a class="pback" href="/kiosk"><span aria-hidden="true">‹</span> Kembali ke station</a>'
    if not typing:
        panel = (
            f'<div class="login__panel">{back}<div class="login__head"><h1>Mode Admin</h1>'
            "<p>Lihat ke kamera di atas layar, lalu ketuk tombol di bawah.</p></div>"
            f'<button type="button" class="btn btn--primary btn--lg face-btn" id="face-start">{ICON_FACE}Masuk dengan wajah</button>'
            '<p class="form-error" id="face-error" role="alert"></p></div>'
        )
    else:
        keys = "".join(
            f'<button type="button" class="btn btn--secondary" data-key="{k}">{k}</button>'
            for k in "123456789"
        )
        pad = (
            f'<div class="keypad-pop" id="pin-pad" role="group" aria-label="Papan angka PIN"><div class="keypad">{keys}'
            '<button type="button" class="btn btn--secondary btn--fn" data-key="B" aria-label="Hapus satu angka">Hapus</button>'
            '<button type="button" class="btn btn--secondary" data-key="0">0</button>'
            '<button type="submit" class="btn btn--primary btn--ok">Masuk</button></div></div>'
        )
        panel = (
            f'<div class="login__panel">{back}<div class="login__head"><h1>Mode Admin</h1></div>'
            '<p class="face-fail" role="alert"><strong>Wajah tidak dikenali 3 kali.</strong>Masuk dengan PIN.</p>'
            '<form class="login-form" id="login-form" autocomplete="off" novalidate>'
            '<label class="field__label" for="pin">PIN admin</label><div class="keypad-anchor">'
            + pin(4, nxt=True, kiosk=True)
            + pad
            + '</div><span class="field__hint" id="pin-hint">PIN terkirim otomatis setelah angka ke-6.</span></form></div>'
        )
    page = f'<div class="page login login--kiosk{" is-typing" if typing else ""}">{hero_aside(True)}{panel}</div>'
    return f'<div class="app"><div id="banners"></div><main class="app-main">{page}</main></div>'


# ---------------- Ringkasan (real server DOM, sample values) ----------------
def ringkasan():
    d = open(os.path.join(S, "dom/ringkasan-rm.html")).read()
    s = d[d.find('<div class="app">') : d.find("</main>")] + "</main></div>"
    s = re.sub(r'<dialog class="psheet".*?</dialog>', "", s, flags=re.S)
    s = re.sub(
        r'<div class="credit page__credit">.*?</div>\s*</div>',
        credit(False, "page__credit") + "</div>",
        s,
        count=1,
        flags=re.S,
    )
    s = s.replace("Alarm terbuka", "Diambil tanpa izin").replace(
        "data-clock>--.--", "data-clock>10.42"
    )
    s = s.replace(
        '<p id="hero-date" class="hero-sub num"></p>',
        '<p id="hero-date" class="hero-sub num">Kamis, 18 Desember 2026</p>',
    )
    for k, v in {
        "alarms": "1",
        "unverified": "0",
        "borrowed": "3",
        "overdue": "1",
    }.items():
        s = s.replace(f'id="stat-{k}">–', f'id="stat-{k}">{v}')
    s = s.replace(
        'class="stat stat--danger"', 'class="stat stat--danger stat--on"'
    ).replace('class="stat stat--warn"', 'class="stat stat--warn stat--on"')
    loans = [
        ("Multimeter #2", "Rizky Pratama · 13321045", "Jumat 19 Des, 10.41", False),
        ("Obeng #1", "Rizky Pratama · 13321045", "Jumat 19 Des, 10.41", False),
        ("Tang potong #1", "Salsabila Putri · 13322017", "Terlambat 3 jam", True),
    ]
    li = "".join(
        f'<li><a href="/admin/monitor"><span><strong>{t}</strong><span class="sub">{w}</span></span>'
        f'<span class="dash-loans__due{" dash-loans__due--late" if late else ""}">{due}</span></a></li>'
        for t, w, due, late in loans
    )
    s = s.replace('<li class="dash-loans__empty">Memuat…</li>', li)
    for k, v in {
        "reader": "Terhubung",
        "nfc": "Terhubung",
        "camera": "Aktif",
        "condition": "Normal",
    }.items():
        s = s.replace(f'id="dev-{k}">–', f'id="dev-{k}">{v}')
    return s


def spec():
    return (
        '<div class="spec"><h1>Credit “Developed with”: satu struktur di semua halaman</h1>'
        "<p>Baris 1: label + garis tipis sampai ujung. Baris 2: logo ITB | garis vertikal | logo TF, lalu Lab Fabrikasi / TF ITB dua baris, rata kiri. Tidak boleh patah baris di 360 px.</p>"
        '<div class="spec__grid">'
        f'<div class="spec__cell"><h2>Gelap: station home, login (hero)</h2><div class="spec__dark">{credit(True)}</div>'
        '<p class="spec__dim">logo 32 px tinggi (ITB 32x32, TF 57x32) · jarak 12 px · teks 14 px · rule #2A5F66</p></div>'
        f'<div class="spec__cell"><h2>Terang: kaki halaman admin PC, login HP</h2><div class="spec__light">{credit(False)}</div>'
        '<p class="spec__dim">logo 32 px · rule = hairline #DDD3B8 · tanpa border-top tambahan pada .page__credit</p></div>'
        f'<div class="spec__cell"><h2>HP 360 px</h2><div class="spec__phone"><div style="max-width:328px">{credit(False)}</div></div>'
        '<p class="spec__dim">logo 28 px · teks 13 px · lebar baris 2 sekitar 215 px · jarak bawah 24 px + safe area di atas tab bar</p></div>'
        "</div></div>"
    )


BOARDS = [  # name, w, h, title, bundle, fn
    ("StHome", 1360, 768, "Station · Home (pinjam saja)", "k", st_home),
    ("StTanpaIzin", 1360, 768, "Station · Alat diambil tanpa izin", "k", st_notice),
    ("StSesiKTM", 1360, 768, "Station · Sesi KTM (pinjam)", "k", st_session),
    ("StSesiSelesai", 1360, 768, "Station · Sesi QR selesai", "k", st_summary),
    ("StLogin", 1360, 768, "Station · Mode Admin (wajah saja)", "a", lambda: login_station(False)),
    (
        "StLoginPIN",
        1360,
        768,
        "Station · Mode Admin, PIN setelah 3x gagal wajah",
        "a",
        lambda: login_station(True),
    ),
    ("PCLogin", 1440, 900, "PC · Mode Admin", "a", lambda: login_remote(0)),
    ("PCRingkasan", 1440, 1180, "PC · Ringkasan, credit di bawah", "a", ringkasan),
    ("PCKredit", 1440, 330, "Spesifikasi credit", "a", spec),
    ("HPLogin", 390, 844, "HP · Mode Admin", "a", lambda: login_remote(4)),
    (
        "HPRingkasan",
        390,
        1400,
        "HP · Ringkasan, credit di atas tab bar",
        "a",
        ringkasan,
    ),
]


def css(files, local):
    out = []
    for f in files:
        t = open(f if f.startswith("/") else REPO + "css/" + f).read()
        for name, blob in FONTS.items():
            t = t.replace(
                "../fonts/" + name, (REPO + "fonts/" + name) if local else blob
            )
        t = t.replace(
            'url("../assets/hero_itb.jpg")',
            f'url("{REPO}assets/hero_itb.jpg")'
            if local
            else f'url("{BLOBS.get("hero_itb.jpg", "")}")',
        )
        out.append(t.replace("html[data-variant] ", "html "))
    return "\n".join(out)


def cp(s):  # round 6 copy: Ringkasan -> Home, pindai -> scan
    for a, b in (("memindai", "men-scan"), ("dipindai", "di-scan"), ("pemindaian", "scan"), ("Pindai", "Scan"), ("pindai", "scan")):
        s = s.replace(a, b)
    return re.sub(r"Ringkasan(?! hari ini| periode)", "Home", s)


def assets(html, local):
    def sub(m):
        path = m.group(1).split("?")[0]
        return (
            REPO + path[len("/static/") :] if local else BLOBS[os.path.basename(path)]
        )

    return re.sub(r'(/static/[^"\')\s]+)', sub, cp(html))


def main():
    for d in ("site", "root/project"):
        os.makedirs(os.path.join(S, d), exist_ok=True)
    dl = lambda f: os.path.join(S, "deltas", f)  # noqa: E731
    bundles = {
        "k": ["tokens.css", "ui.css", "kiosk.css", dl("ui.css"), dl("kiosk.css")],
        "a": [
            "tokens.css",
            "ui.css",
            "pages.css",
            "phone-native.css",
            dl("ui.css"),
            dl("pages.css"),
        ],
    }
    for k, files in bundles.items():
        open(os.path.join(S, f"site/{k}.css"), "w").write(css(files, True))
        open(os.path.join(S, f"{k}-bundle.css"), "w").write(css(files, False))
    heights = {}
    hp = os.path.join(S, "heights.txt")
    if os.path.exists(hp):
        heights = {a: int(b) for a, b in (ln.split() for ln in open(hp) if ln.strip())}
    for name, w, h, title, kind, fn in BOARDS:
        h = heights.get(name, h)
        body = fn()
        tall = name.startswith("HP") or name in ("PCRingkasan", "PCKredit")
        cls = (
            "board-hp"
            if name.startswith("HP")
            else ("on-kiosk" if name.startswith("St") else "board-pc")
        )
        size = f"width: {w}px" + ("" if tall else f"; height: {h}px; overflow: hidden")
        wrap = f'<div class="{cls}" style="{size}">'
        open(os.path.join(S, "site", name + ".html"), "w").write(
            '<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Orbit</title>'
            f'<link rel="stylesheet" href="{kind}.css"><style>body{{margin:0}}{MOCK}</style></head><body>{wrap}{assets(body, True)}</div>{MEASURE}</body></html>'
        )
        if kind + "-bundle.css" not in BLOBS:
            continue
        open(os.path.join(S, "root/project", name + ".dc.html"), "w").write(
            f'<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>{cp(title)}</title>\n<script src="./support.js"></script>\n'
            f'<link rel="stylesheet" href="{BLOBS[kind + "-bundle.css"]}">\n</head>\n<body>\n<x-dc>\n<helmet>\n<style>\nbody{{margin:0}}\n{MOCK}\n</style>\n</helmet>\n'
            f"{wrap}\n{assets(body, False)}\n</div>\n</x-dc>\n"
            f'<script type="text/x-dc" data-dc-script data-props=\'{{"$preview":{{"width":{w},"height":{h}}}}}\'>\nclass Component extends DCLogic {{\n  renderVals() {{\n    return {{}};\n  }}\n}}\n</script>\n</body>\n</html>\n'
        )


main()
