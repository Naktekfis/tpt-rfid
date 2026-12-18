"""Cara pakai (station guide) mockups: site/*.html (local preview) + root/project/*.dc.html (canvas).

Markup = live station DOM (kiosk_dom.html, dumped from the dev app with headless Chrome), edited here.
usage: python3 gen.py [bundle_blob]
"""

import os
import re
import sys

S = os.path.dirname(os.path.abspath(__file__))
STATIC = "/home/ahmad/tpt-rfid/static/"
FONTS = {  # local font -> blob already on the canvas
    "Poppins-Light.woff2": "/_blob/1a266d2a425c2c99d956c3a8b370239f",
    "Poppins-Regular.woff2": "/_blob/7c062e9f1b060ea50fd17e92517fc2b1",
    "Poppins-SemiBold.woff2": "/_blob/4c11ad784cf94325d4b8221fed5ab1ee",
    "Poppins-Bold.woff2": "/_blob/ec23770e03afccbc1b0eaa7593542681",
}
BLOBS = {
    "hero_itb.jpg": "/_blob/10498800b1a52785dd580ac495cf36bc",
    "Logo_ITB_white.png": "/_blob/6b46c1579e0ef79cddfcf58914318ce4",
    "Logo_Teknik_Fisika_white.png": "/_blob/6c1f9952b703a948654f6abbb2e9c8cd",
    "orbit-light.svg": "/_blob/c6e4bc050166c4f04f671e2320eabdaa",
}
BUNDLE = sys.argv[1] if len(sys.argv) > 1 else ""
dom = open(os.path.join(S, "kiosk_dom.html")).read()

# Proposed CSS (goes into static/css/kiosk.css when implemented).
EXTRA = """
/* Home footer, in order of weight: help (icon, biggest) > QR login (bold link) > Admin (plain, muted) */
.rack__help{display:inline-flex;align-items:center;gap:var(--sp-3);min-height:55px;padding:0;border:0;background:none;font:inherit;font-size:1.25rem;color:var(--c-text-muted);cursor:pointer}
.rack__help-icon{display:inline-grid;place-items:center;width:2.5rem;height:2.5rem;background:var(--c-accent);color:var(--c-ink);font-weight:700;font-size:1.375rem}
.rack__help strong{color:var(--c-ink);font-weight:700;text-decoration:underline;text-underline-offset:.2em}
.rack__foot .rack__admin{min-height:55px;padding:0;border:0;font-size:1.0625rem;font-weight:400;color:var(--c-text-muted)}
.legend__hint{margin-left:var(--sp-3);font-weight:600;color:var(--c-ink)}
/* Session: loan period under the tool grid */
.loan-note{margin:var(--sp-5) 0 0;padding:var(--sp-3) var(--sp-4);background:rgb(238 178 58 / .2);border-left:4px solid var(--c-accent);font-size:1.125rem;color:var(--c-ink)}
.guide{display:flex;flex-direction:column;justify-content:center;gap:var(--sp-8);padding:var(--sp-8);min-width:0;overflow:hidden}
.guide h2{margin:0;font-size:var(--fs-xl);font-weight:700;color:var(--c-ink)}
.guide__ways{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--sp-4)}
.guide__way{display:flex;flex-direction:column;gap:var(--sp-4);padding:var(--sp-5);border:1px solid var(--c-hairline);background:#fff}
.guide__way h3{margin:0;font-size:1.25rem;font-weight:700;color:var(--c-ink)}
.guide__way h3 small{display:block;font-size:var(--fs-sm);font-weight:500;color:var(--c-text-muted)}
.guide__way ol{display:flex;flex-direction:column;gap:var(--sp-2);margin:0;padding:0;list-style:none;font-size:1.125rem;line-height:1.4}
.guide__way li{display:flex;gap:var(--sp-2)}
.guide__way li span{flex:none;display:inline-grid;place-items:center;width:1.6rem;height:1.6rem;border:1px solid var(--c-brand);color:var(--c-brand);font-size:.875rem;font-weight:700}
.guide__way--main{border-top:3px solid var(--c-accent)}
.guide__faq{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:var(--sp-8);margin:0}
.guide__faq div{padding:var(--sp-4) 0;border-top:1px solid var(--c-hairline)}
.guide__faq dt{font-weight:700;color:var(--c-ink);font-size:1.125rem}
.guide__faq dd{margin:var(--sp-1) 0 0;color:var(--c-text-muted);font-size:1.0625rem;line-height:1.45}
"""
LOCAL_FIX = "<style>*{animation:none!important;transition:none!important}</style>"


def app():
    i = dom.find('<div class="app">')
    s = dom[i : dom.rfind("</main>")] + "</main></div>"
    s = re.sub(r"<script\b.*?</script>", "", s, flags=re.S)
    s = re.sub(r'<div id="banners">.*?</div></div>', '<div id="banners"></div>', s, 1, re.S)
    # mock reader has no tags: take the filled rack from the approved QR login board
    old = open(os.path.join(S, "../2026-12-17-qr-login/site/KioskQPHome.html")).read()
    for pat in (r'<ul class="rack-list" id="rack-list">.*?</ul>', r'<span class="section-head__meta" id="rack-count">.*?</span>', r'<div class="legend" id="rack-legend">.*?</div>'):
        s = re.sub(pat, lambda _m: re.search(pat, old, re.S).group(0), s, 1, re.S)
    return s


def screen(s, inner):
    """Hide the idle screen and show `inner` as the active screen."""
    a = s.find('<section class="screen screen--idle"')
    b = s.find("</section>", a) + len("</section>")
    return s[:a] + inner + s[b:]


FOOT = (
    '<div class="rack__foot">'
    '<button type="button" class="rack__help" id="guide-open"><span class="rack__help-icon" aria-hidden="true">?</span>'
    '<span>Bingung? <strong>Ketuk di sini</strong></span></button>'
    '<span class="rack__links"><button type="button" class="rack__qr" id="qr-open">QR login</button>'
    '<a class="rack__admin" href="#">Admin</a></span></div>'
)
HINT = '<span class="legend__hint">Ketuk alat untuk melihat detail</span>'


def home():
    s = re.sub(r'<div class="rack__foot">.*?Admin</a>\s*</span>\s*</div>', FOOT, app(), 1, re.S)
    return re.sub(r'(<div class="legend" id="rack-legend">.*?)</div>', lambda m: m.group(1) + HINT + "</div>", s, 1, re.S)


def session():
    d = open(os.path.join(S, "demo_borrowed.html")).read()
    i = d.find('<div class="app">')
    s = re.sub(r"<script\b.*?</script>", "", d[i : d.rfind("</main>")] + "</main></div>", flags=re.S)
    note = '<p class="loan-note"><strong>Pinjaman berlaku 24 jam.</strong> Letakkan kembali di rak sebelum batasnya.</p>'
    return re.sub(r'(<ul class="rack-grid" id="rack-grid">.*?</ul>)', lambda m: m.group(1) + note, s, 1, re.S)


WAYS = [
    (
        "Pinjam",
        "pakai KTM",
        True,
        [
            "Tempelkan KTM sampai nama Anda muncul.",
            "Ambil alat dari rak.",
            "Tekan <strong>Selesai</strong>.",
        ],
    ),
    (
        "Kembalikan",
        "tanpa login",
        False,
        [
            "Letakkan alat di raknya.",
            "Status berubah sendiri dalam beberapa detik.",
            "Tidak perlu tempel KTM.",
        ],
    ),
    (
        "Tidak bawa KTM",
        "pakai QR login",
        False,
        [
            "Ketuk <strong>QR login</strong>, ketik NIM.",
            "Buka email <strong>QR login Orbit</strong> di HP.",
            "Tunjukkan QR ke kamera station.",
        ],
    ),
]
FAQ = [
    (
        "Kartu belum terdaftar?",
        "Temui Pak Indra di lab untuk mendaftarkan KTM atau kartu lain.",
    ),
    (
        "Berapa lama boleh pinjam?",
        "24 jam. Email pengingat dikirim saat batas tiba dan sehari setelahnya.",
    ),
    (
        "Kenapa station berbunyi?",
        "Ada alat yang diambil tanpa sesi. Tempelkan KTM untuk mencatat peminjamannya.",
    ),
    (
        "Dosen atau tendik mau pinjam?",
        "Bisa. Daftar dulu lewat Pak Indra, lalu pinjam seperti biasa.",
    ),
]


def guide():
    brand = re.search(r'<div class="brandbar">.*?</div>', dom, re.S).group(0)
    side = (
        f'<div class="side side--narrow">{brand}<p class="eyebrow">Cara pakai</p>'
        '<h1 class="qr__title">Pinjam alat di station</h1>'
        '<p class="side__copy">Tempelkan KTM kapan saja untuk langsung mulai pinjam.</p>'
        '<div class="side__bottom"><p class="side__countdown num">Kembali ke Home dalam <strong>60 detik</strong></p>'
        '<button type="button" class="btn btn--on-dark-secondary btn--lg btn--block">Tutup</button></div></div>'
    )
    ways = ""
    for title, sub, main, steps in WAYS:
        lis = "".join(
            f'<li><span>{n}</span><p style="margin:0">{t}</p></li>'
            for n, t in enumerate(steps, 1)
        )
        cls = "guide__way guide__way--main" if main else "guide__way"
        ways += f'<section class="{cls}"><h3>{title}<small>{sub}</small></h3><ol>{lis}</ol></section>'
    faq = "".join(f"<div><dt>{q}</dt><dd>{a}</dd></div>" for q, a in FAQ)
    main = (
        f'<div class="guide"><div class="guide__ways">{ways}</div>'
        f'<div><h2>Pertanyaan umum</h2><dl class="guide__faq" style="margin-top:var(--sp-3)">{faq}</dl></div></div>'
    )
    s = app().replace('data-state="idle"', 'data-state="guide"', 1)
    return screen(
        s,
        f'<section class="screen screen--session screen--guide" data-screen="guide">{side}{main}</section>',
    )


def css(local):
    out = ""
    for f in ("tokens.css", "ui.css", "kiosk.css"):
        t = open(STATIC + "css/" + f).read()
        for name, blob in FONTS.items():
            t = t.replace(
                "../fonts/" + name,
                ("file://" + STATIC + "fonts/" + name) if local else blob,
            )
        out += t + "\n"
    return out


def assets(html, local):
    def sub(m):
        path = m.group(1).split("?")[0]
        return (
            ("file://" + STATIC + path[len("/static/") :])
            if local
            else BLOBS[os.path.basename(path)]
        )

    return re.sub(r'(/static/[^"\s)]+)', sub, html)


BOARDS = {
    "StGuideHome": ("Station · 1 Home, Ketuk di sini", home),
    "StGuide": ("Station · 2 Cara pakai", guide),
    "StGuideSesi": ("Station · Sesi, pinjaman 24 jam", session),
}


def main():
    open(os.path.join(S, "site/k.css"), "w").write(css(True))
    open(os.path.join(S, "k-bundle.css"), "w").write(css(False))
    for name, (title, fn) in BOARDS.items():
        body = fn()
        wrap = '<div class="on-kiosk" style="width: 1360px; height: 768px; overflow: hidden">'
        open(os.path.join(S, "site", name + ".html"), "w").write(
            '<!doctype html><html lang="id" class="on-kiosk"><head><meta charset="utf-8">'
            f'<link rel="stylesheet" href="k.css"><style>body{{margin:0}}{EXTRA}</style>{LOCAL_FIX}</head>'
            f"<body>{wrap}{assets(body, True)}</div></body></html>"
        )
        if not BUNDLE:
            continue
        open(os.path.join(S, "root/project", name + ".dc.html"), "w").write(
            f'<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n'
            f'<script src="./support.js"></script>\n<link rel="stylesheet" href="{BUNDLE}">\n</head>\n<body>\n<x-dc>\n'
            f"<helmet>\n<style>\nbody{{margin:0}}\n{EXTRA}\n</style>\n</helmet>\n{wrap}\n{assets(body, False)}\n</div>\n</x-dc>\n"
            '<script type="text/x-dc" data-dc-script data-props=\'{"$preview":{"width":1360,"height":768}}\'>\n'
            "class Component extends DCLogic {\n  renderVals() {\n    return {};\n  }\n}\n</script>\n</body>\n</html>\n"
        )


main()
