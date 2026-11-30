"""PC (1440) and phone (390) admin artboards, ported from the kiosk artboards.

Phone: the kiosk page body (static preview HTML) gets the phone bar + 4-tab nav, then the app's own
static/js/phone-native.js runs in headless Chrome at 390 px and the resulting DOM becomes the artboard.
Usage: pmk.py pc|hp <KioskBoard> <page label>
"""

import os
import re
import subprocess
import sys

S = "/tmp/claude-1000/-home-ahmad-tpt-rfid/848e7023-643a-4d13-81fe-3a7540331462/scratchpad"
P = f"{S}/c/project"
REPO = "file:///home/ahmad/tpt-rfid/static"
ADMIN_CSS = "/_blob/d4e2939cc3c033f75e54c16c62f1dc85"
ITB, TF = (
    "/_blob/58fd655799cd713a49a361742b66ed29",
    "/_blob/8f721171e2ef0f87ce3a3da17eb1be03",
)
BLOBS = {
    "58fd655799cd713a49a361742b66ed29": f"{REPO}/assets/Logo_ITB_white.png",
    "8f721171e2ef0f87ce3a3da17eb1be03": f"{REPO}/assets/Logo_Teknik_Fisika_white.png",
    "8f4608e672b9613282172bc04de2fbcb": f"{REPO}/assets/hero_itb.jpg",
    "72e77d581a30860e6cba3c5ac173bd39": f"{REPO}/assets/placeholder_profile.png",
}
TAB = {
    "": "Ringkasan",
    "Alat di rak": "Alat",
    "Tambah alat": "Alat",
    "Mahasiswa": "Mahasiswa",
    "Daftar mahasiswa": "Mahasiswa",
    "Riwayat": "Lainnya",
    "Keamanan": "Lainnya",
    "Perekaman UHF": "Lainnya",
}
PARENT = {
    "Tambah alat": "Alat",
    "Daftar mahasiswa": "Mahasiswa",
}  # pages reached by a button, so they get a back link
ICON = {
    "Ringkasan": "M3 11l9-8 9 8M5 9.5V21h5v-6h4v6h5V9.5",
    "Alat": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    "Mahasiswa": "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8",
}


# ---------- remote (PC + phone) differences, applied to the page body ----------


def remote_tweaks(body, page):
    if (
        page == "Mahasiswa"
    ):  # Daftar mahasiswa is a button here (phone has no Mahasiswa dropdown)
        body = body.replace(
            '<span class="section-head__meta num">Diperbarui 14.32</span>',
            '<div class="page-head__actions"><span class="section-head__meta num" id="updated">Diperbarui 14.32</span>'
            '<a class="btn btn--primary" href="#">Daftar mahasiswa</a></div>',
            1,
        )
    if page == "Keamanan":  # face enrolment needs the kiosk camera
        body = re.sub(
            r'<form class="form face-enrol" id="enrol-form".*?</form>',
            '<p class="field__hint" id="enrol-remote">Pendaftaran wajah hanya bisa di layar kiosk (pakai kamera rak).</p>',
            body,
            flags=re.S,
        )
    return body


def tambah_pc(body):  # a USB reader plugged into this PC (Web Serial, Chrome/Edge)
    return body.replace(
        '<div class="local-reader" id="local-reader" hidden>',
        '<div class="local-reader" id="local-reader">',
    )


# ---------- phone ----------


TITLE = {"": "Ringkasan", "Alat di rak": "Alat", "Mahasiswa": "Mahasiswa", "Daftar mahasiswa": "Daftar mahasiswa",
         "Riwayat": "Riwayat", "Keamanan": "Keamanan"}
ACTION = {"Mahasiswa": ("+ Daftar", "Daftar mahasiswa"), "Riwayat": ("Ekspor", "Ekspor riwayat")}
# Phone hides Tambah alat and Perekaman UHF (user, 2026-11-29): the pages stay, the phone UI has no way in.
MORE = ("Riwayat", "Keamanan")


def phone_bar(page):
    if page in PARENT:
        left = f'<a class="topbar__back" href="#"><span aria-hidden="true">‹</span> {PARENT[page]}</a>'
    else:
        left = (f'<span class="brandbar__logos"><img src="{ITB}" alt="Institut Teknologi Bandung">'
                f'<span class="kbrand__rule" aria-hidden="true"></span><img src="{TF}" alt="Teknik Fisika ITB"></span>')
    act = ""
    if page in ACTION:
        act = f'<a class="ptop__action" href="#" aria-label="{ACTION[page][1]}">{ACTION[page][0]}</a>'
    return (f'<header class="topbar topbar--admin ptop"><span class="ptop__left">{left}</span>'
            f'<span class="ptop__title">{TITLE[page]}</span><span class="ptop__right">{act}</span></header>')


def psheet(title, items, cur=""):
    lis = ""
    for label, kind in items:
        if kind == "out":
            lis += f'<li class="psheet__gap"><a class="psheet__out" href="#">{label}</a></li>'
        elif kind == "btn":
            lis += f'<li><button type="button">{label}</button></li>'
        else:
            c = ' aria-current="page"' if label == cur else ""
            lis += f'<li><a href="#"{c}>{label}</a></li>'
    return (f'<div class="psheet__scrim" aria-hidden="true"></div><div class="psheet" role="dialog" aria-modal="true" aria-label="{title}">'
            f'<div class="sheet__grab" aria-hidden="true"></div><div class="sheet__title">{title}</div><ul class="psheet__list">{lis}</ul></div>')


def phone_nav(page, open_more=False):
    cur = TAB[page]
    items = ""
    for t in ("Ringkasan", "Alat", "Mahasiswa"):
        a = ' aria-current="page"' if t == cur else ""
        items += (f'<li><a href="#"{a}><svg class="tab__icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="{ICON[t]}"></path></svg>'
                  f'<span>{t}</span></a></li>')
    sa = ' aria-current="page"' if cur == "Lainnya" or open_more else ""
    items += (f'<li class="site-nav__lainnya"><a href="#"{sa} aria-haspopup="dialog"><svg class="tab__icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
              f'<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3.5"></path></svg><span>Lainnya</span></a></li>')
    nav = f'<nav class="site-nav site-nav--4" aria-label="Menu admin"><ul>{items}</ul></nav>'
    if open_more:
        nav += psheet("Lainnya", [(p, "link") for p in MORE] + [("Keluar", "out")], cur=page)
    return nav


def hp_tweaks(body, page):
    if page == "Alat di rak":
        body = body.replace('<a class="btn btn--primary" href="#">Tambah alat / foto</a>', "")
    if page == "Mahasiswa":
        body = body.replace('<a class="btn btn--primary" href="#">Daftar mahasiswa</a>', "")  # it is "+ Daftar" in the bar
        # Students first (the priority), roster second, as two segments.
        r0 = body.index('<section class="section" aria-labelledby="roster-title">')
        r1 = body.index("</section>", r0) + len("</section>")
        roster = body[r0:r1].replace('<section class="section"', '<section class="section" data-pane="Daftar NIM"', 1)
        body = body[:r0] + body[r1:]
        st = body.index('<section class="section" aria-labelledby="students-title">')
        st_end = body.index("</section>", st) + len("</section>")
        students = body[st:st_end].replace('<section class="section"', '<section class="section" data-pane="Mahasiswa"', 1)
        body = body[:st] + students + roster + body[st_end:]
    if page == "Riwayat":
        body = re.sub(r'<div class="page-head__actions">.*?</div>', "", body, count=1, flags=re.S)  # in the Ekspor sheet
    return body


def to_file_urls(s):
    for k, v in BLOBS.items():
        s = s.replace(f"/_blob/{k}", v)
    return s


def to_blobs(s):
    for k, v in BLOBS.items():
        s = s.replace(v, f"/_blob/{k}")
    return s


def page_body(preview_html):
    """The .page--admin block of a kiosk preview file (header already inlined there)."""
    s = open(preview_html).read()
    a = s.index('<div class="page page--admin"')
    b = s.rindex("</main>")
    return s[a:b]


def head_links():
    css = ["tokens.css", "ui.css", "pages.css", "phone-native.css"]
    links = "".join(f'<link rel="stylesheet" href="{REPO}/css/{c}">' for c in css)
    h = "/home/ahmad/tpt-rfid/.claude/handoff/2026-11-29-kiosk-ui"
    return (
        links
        + f'<link rel="stylesheet" href="file://{h}/proposal.css"><link rel="stylesheet" href="file://{h}/kiosk-shell.css">'
    )


def phone(board, page, body, open_more=False, name=None, sheet=""):
    body = hp_tweaks(body, page)
    pushed = " app--pushed" if page in PARENT else ""
    app = (
        f'<div class="app{pushed}">{phone_bar(page)}{phone_nav(page, open_more)}<div id="banners"></div>'
        f'<main class="app-main">{body}</main>{sheet}</div>'
    )
    pre = (
        f'<!doctype html><html lang="id" data-variant="b"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f'{head_links()}</head><body>{to_file_urls(app)}<script src="{REPO}/js/ui.js"></script><script src="{REPO}/js/phone-native.js"></script></body></html>'
    )
    open(f"{S}/shot/{name}.pre.html", "w").write(pre)
    dom = subprocess.run(
        [
            "google-chrome",
            "--headless=new",
            "--allow-file-access-from-files",
            "--window-size=390,844",
            "--virtual-time-budget=2000",
            "--dump-dom",
            f"file://{S}/shot/{name}.pre.html" + os.environ.get("PANE", ""),
        ],
        capture_output=True,
        text=True,
    ).stdout
    inner = dom[
        dom.index('<div class="app') : dom.rindex("</div>", 0, dom.index("<script"))
        + 6
    ]
    inner = re.sub(r'<dialog class="sheet".*?</dialog>', "", inner, flags=re.S)
    return to_blobs(inner)


# ---------- artboard files ----------


def dc(title, root_html, w, h):
    return f'''<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>{title}</title>
<script src="./support.js"></script>
<link rel="stylesheet" href="{ADMIN_CSS}">
</head>
<body>
<x-dc>
<helmet>
<style>
body{{margin:0}}
a{{color:#005aab}}a:hover{{color:#003f7a}}
</style>
</helmet>
{root_html}
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{{"$preview":{{"width":{w},"height":{h}}}}}'>
class Component extends DCLogic {{
  renderVals() {{
    return {{}};
  }}
}}
</script>
</body>
</html>
'''


def measure(html_file, width):
    """Content height of a rendered page (the app shell is 100dvh, so render tall and find the last ink)."""
    src = open(html_file).read().replace("</head>", "<style>.app{height:auto!important;min-height:0!important;overflow:visible!important}</style></head>")
    html_file = html_file.replace(".html", ".measure.html")
    open(html_file, "w").write(src)
    png = html_file.replace(".html", ".png")
    subprocess.run(
        [
            "google-chrome",
            "--headless=new",
            "--hide-scrollbars",
            "--allow-file-access-from-files",
            f"--window-size={width},3000",
            f"--screenshot={png}",
            f"file://{html_file}",
        ],
        capture_output=True,
    )
    from PIL import Image

    im = Image.open(png).convert("L")
    w, h = im.size
    px = im.load()
    return max(y for y in range(h) if any(px[x, y] < 245 for x in range(0, w, 3))) + 1


if __name__ == "__main__":
    kind, board, page = sys.argv[1], sys.argv[2], sys.argv[3]
    out = (
        sys.argv[4]
        if len(sys.argv) > 4
        else ("PC" if kind == "pc" else "HP") + board.replace("Kiosk", "")
    )
    if kind == "pc":
        s = open(f"{P}/{board}.dc.html").read()
        s = s.replace(
            '<div class="app" style="width: 1360px; height: 768px; min-height: 0; overflow: hidden;">',
            '<div class="app" style="width: 1440px;">',
        )
        s = s.replace(
            '<div class="app" style="width: 1360px;">',
            '<div class="app" style="width: 1440px;">',
        )
        s = s.replace("<title>Kiosk · ", "<title>PC · ")
        s = remote_tweaks(s, page)
        if page == "Tambah alat":
            s = tambah_pc(s)
        open(f"{P}/{out}.dc.html", "w").write(s)
    else:
        body = remote_tweaks(page_body(f"{S}/shot/{board}.html"), page)
        inner = phone(board, page, body, name=out)
        open(f"{P}/{out}.dc.html", "w").write(
            dc(f"HP · {page or 'Ringkasan'}", inner, 390, 844)
        )
        # Preview file for the screenshot: same DOM with file URLs and CSS links.
        open(f"{S}/shot/{out}.html", "w").write(
            f'<!doctype html><html lang="id" data-variant="b"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width">{head_links()}</head><body>{to_file_urls(inner)}</body></html>'
        )
    print(out)
