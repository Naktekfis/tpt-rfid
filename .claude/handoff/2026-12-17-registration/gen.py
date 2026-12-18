"""Daftar non-mahasiswa mockup: local previews (site/*.html) and canvas artboards (root/project/*.dc.html)."""

import os

S = os.path.dirname(os.path.abspath(__file__))
REPO = "/home/ahmad/tpt-rfid/static/"
CSS_BLOB = (
    "/_blob/2d07cf57f498b98ad73cc5fb7a7646c8"  # bundle already on the Analitik canvas
)
ORBIT_BLOB = "/_blob/c6e4bc050166c4f04f671e2320eabdaa"

# Rules only this mockup needs. Desktop: three equal step columns split by hairlines, footer bar for Daftar.
EXTRA = """
.seg{display:flex}
.seg>button{flex:1 1 0;min-height:48px;margin-left:-1px;border:1px solid var(--c-text-subtle);background:var(--c-surface);color:var(--c-ink);font:600 var(--fs-md)/1 var(--font-sans);cursor:pointer}
.seg>button:first-child{margin-left:0}
.seg>button[aria-checked="true"]{position:relative;background:var(--c-ink);border-color:var(--c-ink);color:#fff}
.on-kiosk .seg>button{min-height:55px}
.knav__panel .knav__new::after{content:"baru";margin-left:12px;padding:2px 8px;background:var(--c-accent);color:var(--c-ink);font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase}
.opt{font-weight:400;color:var(--c-text-muted)}
.nm-head{margin-bottom:var(--sp-4)}
.nm-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));column-gap:var(--sp-16,64px);border-top:1px solid var(--c-ink)}
.nm-step{display:flex;flex-direction:column;gap:var(--sp-3);min-width:0;position:relative;padding:var(--sp-4) 0 var(--sp-5)}
.nm-step+.nm-step::before{content:"";position:absolute;top:0;bottom:0;left:calc(var(--sp-16,64px) / -2);border-left:var(--hairline)}
.nm-step .field{gap:4px}
.nm-frame{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;width:100%;height:190px;background:var(--c-dark-2);color:var(--c-on-dark-subtle);font-size:var(--fs-sm)}
.nm-frame--card{background:var(--c-fill);color:var(--c-text-muted)}
.nm-frame svg{width:56px;height:56px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
.nm-step p{margin:0}
.nm-step .btn{align-self:flex-start}
.nm-foot{display:flex;align-items:center;justify-content:space-between;gap:var(--sp-6);padding-top:var(--sp-3);border-top:var(--hairline)}
.nm-foot p{margin:0;color:var(--c-text-muted)}
.nm-foot .form__actions{display:flex;align-items:center;gap:var(--sp-6);margin:0}
.nm-tag{display:inline-block;margin-right:8px;padding:1px 8px;border:1px solid var(--c-hairline);font-size:12px;font-weight:600;color:var(--c-ink)}
@media (max-width:760px){
 .seg>button{min-height:44px;font-size:15px}
 .m-tabs{margin:0 -16px;padding:8px 16px 0}
 .m-chips{display:flex;gap:8px;margin:0 -16px;padding:12px 16px 8px;overflow-x:auto}
 .m-search{margin:0 0 4px}
 .m-search .input{width:100%}
 .pf{padding-top:0!important;padding-bottom:0!important}
 .pf .m-sec:first-child{border-top:0}
 .pf .m-sec{display:flex;flex-direction:column;gap:14px}
 .pf .field{gap:6px}
 .pf .field .input{width:100%;min-height:44px}
 .pf-h{display:flex;align-items:center;gap:10px;margin:0;font-size:17px;font-weight:700;color:var(--c-ink)}
 .pf-h .reg-step__no{width:24px;height:24px;font-size:13px}
 .pf-row{display:flex;gap:14px;align-items:center}
 .pf-row .nm-frame{flex:none;width:104px;height:130px;gap:6px;font-size:12px;text-align:center}
 .pf-row .nm-frame svg{width:36px;height:36px}
 .pf-row div{display:flex;flex-direction:column;gap:10px;min-width:0}
 .pf-row p{margin:0;font-size:14px;line-height:1.45;color:var(--c-ink)}
 .pf-bar{position:sticky;bottom:0;z-index:5;margin:0 -16px;padding:12px 16px 16px;background:var(--c-surface);border-top:var(--hairline)}
 .pf-bar p{margin:0 0 8px;font-size:13px;color:var(--c-text-muted)}
 .pf-bar .btn{width:100%;min-height:48px}
 .ptop__left:has(.topbar__back){align-self:end;padding-bottom:6px}
 .ptop__left .topbar__back{min-height:0;font-size:16px;line-height:1.3}
}
"""

ICONS = [
    ("Ringkasan", "M3 11l9-8 9 8M5 9.5V21h5v-6h4v6h5V9.5", ""),
    ("Alat", "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", ""),
    (
        "Peminjam",
        "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8",
        "",
    ),
    ("Lainnya", "M5 12h.01M12 12h.01M19 12h.01", ' stroke-width="3.5"'),
]
FACE = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="9" r="4"></circle><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"></path></svg>'
CARD = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="6" width="13" height="12"></rect><path d="M19 9a5 5 0 0 1 0 6M21.5 7a8.5 8.5 0 0 1 0 10"></path></svg>'
CUR = ' aria-current="page"'


def k_header(orbit, open_group=None, here=None):
    groups = {
        "Alat": ["Alat di rak", "Tambah alat"],
        "Peminjam": ["Peminjam", "Daftar mahasiswa", "Daftar non-mahasiswa"],
        "Lainnya": ["Riwayat", "Analitik", "Keamanan", "Perekaman UHF"],
    }
    nav = ""
    for g, items in groups.items():
        links = "".join(
            f'<a href="#"{" class=" + chr(34) + "knav__new" + chr(34) if n == "Daftar non-mahasiswa" else ""}{CUR if n == here else ""}>{n}</a>'
            for n in items
        )
        nav += (
            f'<details class="knav__item{" is-current" if g == "Peminjam" else ""}"{" open" if g == open_group else ""}>'
            f'<summary>{g}</summary><div class="knav__panel">{links}</div></details>'
        )
    return (
        f'<header class="topbar topbar--admin topbar--kiosk"><a class="topbar__brand kbrand" href="#"><img class="orbit" src="{orbit}" alt="Orbit" width="246" height="73"></a>'
        f'<nav class="knav" aria-label="Menu admin">{nav}</nav><span class="topbar__clock num">10.42</span>'
        '<a class="btn btn--danger topbar__exit" href="#">Keluar</a></header>'
    )


def p_header(orbit, title, action="", back=False):
    left = (
        '<a class="topbar__back" href="#">Batal</a>'
        if back
        else f'<img class="orbit" src="{orbit}" alt="Orbit" width="246" height="73">'
    )
    bar = (
        f'<header class="topbar topbar--admin ptop"><span class="ptop__left">{left}</span>'
        f'<span class="ptop__title">{title}</span><span class="ptop__right">{action}</span></header>'
    )
    if back:
        return bar
    tabs = "".join(
        f'<li><a href="#"{CUR if n == "Peminjam" else ""}><svg class="tab__icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="{d}"{x}></path></svg><span>{n}</span></a></li>'
        for n, d, x in ICONS
    )
    return bar + f'<nav class="site-nav" aria-label="Menu admin"><ul>{tabs}</ul></nav>'


def seg():
    b = "".join(
        f'<button type="button" role="radio" aria-checked="{str(o == "Dosen").lower()}">{o}</button>'
        for o in ("Dosen", "Tendik", "Lain-lain")
    )
    return f'<div class="field"><span class="field__label" id="nm-kat">Kategori</span><div class="seg" role="radiogroup" aria-labelledby="nm-kat">{b}</div></div>'


FIELDS = (
    '<div class="field"><label class="field__label" for="nm-name">Nama lengkap</label>'
    '<input class="input" id="nm-name" type="text" placeholder="Contoh: Dr. Budi Santoso"></div>'
    '<div class="field"><label class="field__label" for="nm-email">Email</label>'
    '<input class="input" id="nm-email" type="email" placeholder="nama@itb.ac.id"></div>'
    '<div class="field"><label class="field__label" for="nm-unit">Unit atau instansi <span class="opt">(opsional)</span></label>'
    '<input class="input" id="nm-unit" type="text" placeholder="Contoh: KK Instrumentasi dan Kontrol"></div>'
)
MISSING = "Belum lengkap: nama, email, foto wajah, kartu."


def step(no, title, cls="", tag="h2", hcls="reg-step__title"):
    c = f"{hcls} {cls}".strip()
    return f'<{tag} class="{c}"><span class="reg-step__no"><span>{no}</span></span> {title}</{tag}>'


def nim_step(kiosk):
    mode = 'inputmode="none" readonly' if kiosk else 'inputmode="numeric"'
    return (
        '<div class="field"><label class="visually-hidden" for="nim">NIM</label>'
        f'<input class="input input--nim" id="nim" type="text" maxlength="8" {mode} value="13323110" aria-describedby="nim-hint">'
        '<span class="field__hint" id="nim-hint">8 digit, diawali 133.</span></div>'
        '<div class="nim-match" role="status"><strong>Dimas Pratama</strong><span class="sub num">13323110@mahasiswa.itb.ac.id</span></div>'
        '<p class="field__hint">Nama dan email diambil dari Daftar NIM.</p>'
    )


FORMS = {  # kind: title, step-1 title, missing, step 1 done
    "nm": ("Daftar non-mahasiswa", "Data diri", MISSING, False),
    "mhs": ("Daftar mahasiswa", "NIM", "Belum lengkap: foto wajah, kartu.", True),
}


def k_form(orbit, kind="nm"):
    title, s1, missing, done = FORMS[kind]
    body1 = nim_step(True) if kind == "mhs" else seg() + FIELDS
    c1, c2 = ("is-done", "is-next") if done else ("", "")
    return (
        f'<div class="app on-kiosk">{k_header(orbit, here=title)}<main class="app-main"><div class="page page--admin">'
        '<a class="pback no-phone" href="#"><span aria-hidden="true">‹</span> Kembali</a>'
        '<form class="form" autocomplete="off" novalidate>'
        f'<div class="page-head nm-head"><div><h1>{title}</h1></div></div>'
        '<div class="nm-steps">'
        f'<div class="nm-step">{step(1, s1, c1)}{body1}</div>'
        f'<div class="nm-step">{step(2, "Foto wajah", c2)}<div class="nm-frame">{FACE}Belum ada foto</div>'
        '<p>Tekan Ambil foto, lalu lihat ke kamera.</p><button type="button" class="btn btn--secondary">Ambil foto</button></div>'
        f'<div class="nm-step">{step(3, "Kartu NFC")}<div class="nm-frame nm-frame--card">{CARD}Belum ada kartu</div>'
        '<p>Tekan Baca kartu, lalu tempelkan kartu ke pembaca.</p><button type="button" class="btn btn--secondary">Baca kartu</button></div>'
        "</div>"
        f'<div class="nm-foot"><p>{missing}</p><div class="form__actions"><a href="#">Batal</a>'
        '<button type="submit" class="btn btn--primary btn--lg" disabled>Daftar</button></div></div>'
        "</form></div></main></div>"
    )


def p_form(orbit, kind="nm"):
    title, s1, missing, done = FORMS[kind]
    body1 = nim_step(False) if kind == "mhs" else seg() + FIELDS
    c1, c2 = ("is-done", "is-next") if done else ("", "")

    def h(no, t, cls=""):
        return step(no, t, cls, hcls="pf-h reg-step__title")

    return (
        f'<div class="app app--pushed">{p_header(orbit, title, back=True)}<main class="app-main"><div class="page page--admin pf">'
        '<form class="form" autocomplete="off" novalidate>'
        f'<section class="m-sec">{h(1, s1, c1)}{body1}</section>'
        f'<section class="m-sec">{h(2, "Foto wajah", c2)}<div class="pf-row"><span class="nm-frame">{FACE}Belum ada foto</span>'
        '<div><p>Tekan Ambil foto, lalu lihat ke kamera.</p><button type="button" class="btn btn--secondary">Ambil foto</button></div></div></section>'
        f'<section class="m-sec">{h(3, "Kartu NFC")}<div class="pf-row"><span class="nm-frame nm-frame--card">{CARD}Belum ada kartu</span>'
        '<div><p>Tekan Baca kartu, lalu tempelkan kartu ke bagian belakang HP.</p><button type="button" class="btn btn--secondary">Baca kartu</button></div></div></section>'
        f'<div class="pf-bar"><p>{missing}</p><button type="submit" class="btn btn--primary" disabled>Daftar</button></div>'
        "</form></div></main></div>"
    )


PEOPLE = [  # name, category, unit, email, card, loan (unit, due, late)
    (
        "Dr. Hendra Wijaya",
        "Dosen",
        "KK Instrumentasi dan Kontrol",
        "hendra.w@itb.ac.id",
        True,
        ("Multimeter #2", "18 Des, 10.30", False),
    ),
    (
        "Ayu Lestari",
        "Tendik",
        "Lab Fisika Bangunan",
        "ayu.lestari@itb.ac.id",
        True,
        None,
    ),
    (
        "Kevin Halim",
        "Lain-lain",
        "Peneliti tamu",
        "kevin.halim@gmail.com",
        True,
        ("Solder #1", "16 Des, 15.00", True),
    ),
    (
        "Dr. Maya Sari",
        "Dosen",
        "KK Fisika Bangunan",
        "maya.sari@itb.ac.id",
        False,
        None,
    ),
]


def k_list(orbit):
    rows = ""
    for n, k, u, e, card, loan in PEOPLE:
        c = (
            '<span class="status">Terdaftar</span>'
            if card
            else '<span class="status status--muted">Belum ada</span>'
        )
        if loan:
            due = f"Terlambat · {loan[1]}" if loan[2] else f"Batas: {loan[1]}"
            ln = f'<div><strong>{loan[0]}</strong><span class="sub{" status--warn" if loan[2] else ""}">{due}</span></div>'
        else:
            ln = '<span class="muted">Tidak ada pinjaman aktif</span>'
        rows += (
            f'<tr><td><strong>{n}</strong><span class="sub"><span class="nm-tag">{k}</span>{u}</span></td>'
            f'<td><span class="num">{e}</span></td><td>{c}</td><td>{ln}</td>'
            '<td class="actions"><button type="button" class="btn btn--secondary btn--sm rowmenu__button">Kelola <span class="rowmenu__caret" aria-hidden="true">▾</span></button></td></tr>'
        )
    return (
        f'<div class="app on-kiosk">{k_header(orbit, open_group="Peminjam", here="Peminjam")}<main class="app-main"><div class="page page--admin">'
        '<a class="pback no-phone" href="#"><span aria-hidden="true">‹</span> Kembali</a>'
        '<div class="page-head"><div><h1>Peminjam</h1><p>Semua yang bisa meminjam alat.</p></div>'
        '<div class="page-head__actions"><a class="btn btn--primary" href="#">+ Daftar non-mahasiswa</a></div></div>'
        '<div class="atabs" role="tablist" aria-label="Jenis peminjam"><a href="#" role="tab" aria-selected="false">Mahasiswa</a><a href="#" role="tab" aria-selected="true">Non-mahasiswa</a></div>'
        '<section class="section" aria-labelledby="nm-title"><div class="section-head"><h2 id="nm-title">Non-mahasiswa</h2><span class="section-head__meta">4 orang, 3 dengan kartu terdaftar</span></div>'
        '<div class="toolbar"><div class="field field--grow"><label class="field__label" for="nm-search">Cari</label><input class="input input--sm" id="nm-search" type="search" placeholder="Nama, email, atau unit"></div>'
        '<div class="field"><label class="field__label" for="nm-filter">Tampilkan</label><select class="input input--sm" id="nm-filter"><option>Semua kategori</option><option>Dosen</option><option>Tendik</option><option>Lain-lain</option><option>Sedang meminjam</option><option>Kartu belum terdaftar</option></select></div></div>'
        '<table class="table"><thead><tr><th scope="col">Nama</th><th scope="col">Email</th><th scope="col">Kartu</th><th scope="col">Pinjaman aktif</th><th scope="col"><span class="visually-hidden">Tindakan</span></th></tr></thead>'
        f"<tbody>{rows}</tbody></table></section></div></main></div>"
    )


def p_list(orbit):
    rows = ""
    for n, k, u, e, card, loan in PEOPLE:
        if loan:
            warn = ' style="color: var(--c-warn); font-weight: 600"' if loan[2] else ""
            sub = "Terlambat" if loan[2] else "Batas " + loan[1].split(",")[0]
            val = f'{loan[0]}<span class="m-row__vs"{warn}>{sub}</span>'
        elif not card:
            val = '<span class="m-row__vs">Kartu belum ada</span>'
        else:
            val = ""
        rows += f'<li class="m-row"><span class="m-row__main"><span class="m-row__name">{n}</span><span class="m-row__meta">{k} · {u}</span></span><span class="m-row__val">{val}</span></li>'
    chips = "".join(
        f'<button type="button" class="m-chip"{" aria-pressed=" + chr(34) + "true" + chr(34) if c == "Semua" else ""}>{c}</button>'
        for c in ("Semua", "Dosen", "Tendik", "Lain-lain")
    )
    action = '<a class="ptop__action" href="#" aria-label="Daftar non-mahasiswa">+ Daftar</a>'
    return (
        f'<div class="app">{p_header(orbit, "Peminjam", action=action)}<main class="app-main"><div class="page page--admin">'
        '<div class="atabs m-tabs" role="tablist" aria-label="Jenis peminjam"><a href="#" role="tab" aria-selected="false">Mahasiswa</a><a href="#" role="tab" aria-selected="true">Non-mahasiswa</a></div>'
        f'<div class="m-chips" role="group" aria-label="Kategori">{chips}</div>'
        '<div class="field m-search"><label class="visually-hidden" for="pm-search">Cari</label><input class="input input--sm" id="pm-search" type="search" placeholder="Cari nama, email, atau unit"></div>'
        f'<ul class="m-list">{rows}</ul>'
        "</div></main></div>"
    )


BOARDS = [  # file stem, width, title, render
    ("KioskMhsDaftar", 1360, "Station · Daftar mahasiswa", lambda o: k_form(o, "mhs")),
    ("HPMhsDaftar", 390, "HP · Daftar mahasiswa", lambda o: p_form(o, "mhs")),
    ("KioskNMMenu", 1360, "Station · menu Peminjam", k_list),
    ("KioskNMDaftar", 1360, "Station · Daftar non-mahasiswa", k_form),
    ("HPNMPeminjam", 390, "HP · Peminjam, tab Non-mahasiswa", p_list),
    ("HPNMDaftar", 390, "HP · Daftar non-mahasiswa", p_form),
]
LOCAL_FIX = "<style>.app,.app-main{height:auto!important;min-height:0!important;overflow:visible!important} *{animation:none!important;transition:none!important}</style>"


def bundle():
    parts = []
    for f in ["tokens.css", "ui.css", "pages.css", "phone-native.css"]:
        t = open(REPO + "css/" + f).read()
        if f == "tokens.css":
            t = t.replace("../fonts/", REPO + "fonts/")
        if f == "phone-native.css":
            t = t.replace("html[data-variant] ", "html ")
        parts.append(t)
    open(os.path.join(S, "site/bundle.css"), "w").write("\n".join(parts))


def main():
    bundle()
    os.makedirs(os.path.join(S, "root/project"), exist_ok=True)
    heights = {}
    hp = os.path.join(S, "heights.txt")
    if os.path.exists(hp):
        for line in open(hp):
            k, v = line.split()
            heights[k] = max(int(v), 844) if k.startswith("HP") else max(int(v), 768)
    for name, w, title, fn in BOARDS:
        open(os.path.join(S, "site", name + ".html"), "w").write(
            '<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<link rel="stylesheet" href="bundle.css"><style>{EXTRA}</style>{LOCAL_FIX}</head><body>{fn(REPO + "assets/orbit-light.svg")}</body></html>'
        )
        h = heights.get(name, 900)
        open(os.path.join(S, "root/project", name + ".dc.html"), "w").write(
            f'<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n<script src="./support.js"></script>\n'
            f'<link rel="stylesheet" href="{CSS_BLOB}">\n</head>\n<body>\n<x-dc>\n<helmet>\n<style>\nbody{{margin:0}}\na{{color:#0a464e}}a:hover{{color:#062f34}}\n{EXTRA}\n</style>\n</helmet>\n'
            f'<div style="width: {w}px">\n{fn(ORBIT_BLOB)}\n</div>\n</x-dc>\n'
            f'<script type="text/x-dc" data-dc-script data-props=\'{{"$preview":{{"width":{w},"height":{h}}}}}\'>\nclass Component extends DCLogic {{\n  renderVals() {{\n    return {{}};\n  }}\n}}\n</script>\n</body>\n</html>\n'
        )


main()
