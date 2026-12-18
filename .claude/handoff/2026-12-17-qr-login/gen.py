"""QR (Verified ID) login mockups: local previews (site/*.html) and canvas artboards (root/project/*.dc.html).

Markup comes from the real demo pages (scripts/build_demo.py, dumped with headless Chrome) and is edited here.
usage: python3 gen.py <kiosk_dom.html> <reg_dom.html> [blobs.json]
"""

import json
import os
import re
import sys

sys.path.insert(0, "/tmp/claude-1000/s/832471883417/scratchpad/pylib")
import segno  # noqa: E402  (scratch install, mockup only)

S = os.path.dirname(os.path.abspath(__file__))
REPO = "/home/ahmad/tpt-rfid/static/"
FONTS = {  # local font -> blob already on the canvas
    "Poppins-Light.woff2": "/_blob/1a266d2a425c2c99d956c3a8b370239f",
    "Poppins-Regular.woff2": "/_blob/7c062e9f1b060ea50fd17e92517fc2b1",
    "Poppins-SemiBold.woff2": "/_blob/4c11ad784cf94325d4b8221fed5ab1ee",
    "Poppins-Bold.woff2": "/_blob/ec23770e03afccbc1b0eaa7593542681",
}
kdom, rdom = open(sys.argv[1]).read(), open(sys.argv[2]).read()
BLOBS = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else {}

# Placeholder deep link: a real, scannable QR that leads nowhere.
QR = (
    segno.make(
        "openid-vc://?request_uri=https://orbit.example.invalid/vc/req/7f3c2a9e",
        error="m",
    )
    .svg_inline(scale=8, border=0, dark="#0b1f22", omitsize=True)
    .replace(
        "<svg ",
        '<svg class="qr-code" role="img" aria-label="QR untuk Microsoft Authenticator" ',
        1,
    )
)

CHECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M8 12.5l2.7 2.7L16 9.8"></path></svg>'
QR_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2zM14 18h2M18 14h2"></path></svg>'

EXTRA = """
/* phone board grows with its content */
.board-hp .app,.board-hp .app-main{height:auto!important;min-height:0!important;overflow:visible!important}
/* kiosk: QR screens */
.qr-start{align-self:flex-start;margin-top:var(--sp-2)}
.qr-title{margin:0;font-size:2rem;line-height:1.15;font-weight:700;color:#fff}
.qr-steps{display:flex;flex-direction:column;gap:var(--sp-4);margin:0;padding:0;list-style:none;font-size:1.125rem;line-height:1.4;color:var(--c-on-dark-soft)}
.qr-steps li{display:flex;gap:var(--sp-3);align-items:flex-start}
.qr-steps span{flex:none;display:inline-grid;place-items:center;width:2rem;height:2rem;border:1px solid var(--c-accent);color:var(--c-accent);font-weight:700}
.qr-steps p{margin:0;padding-top:.15rem}
.qr-steps li.is-done{color:var(--c-on-dark-muted)}
.qr-steps li.is-done span{background:var(--c-accent);color:var(--c-ink)}
.qr-steps li.is-now{color:#fff;font-weight:600}
.qr-main{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:var(--sp-5);padding:var(--sp-8)}
.qr-box{position:relative;padding:28px;background:#fff;border:1px solid var(--c-ink)}
.qr-box .qr-code{display:block;width:400px;height:400px}
.qr-box__over{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;background:rgb(255 255 255 / .9);color:var(--c-ink);font-size:1.5rem;font-weight:700}
.qr-box__over svg{width:88px;height:88px;fill:none;stroke:var(--c-brand);stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.qr-cap{margin:0;font-size:1.125rem;color:var(--c-text-muted);text-align:center}
.qr-cap strong{color:var(--c-ink)}
/* kiosk: camera viewfinder for QR pribadi */
.cam-view{position:relative;width:640px;height:440px;background:#11292c;display:grid;place-items:center;overflow:hidden}
.cam-view__guide{width:260px;height:260px;border:3px solid var(--c-accent);box-shadow:0 0 0 2000px rgb(0 0 0 / .25)}
.cam-view__live{position:absolute;top:14px;left:16px;display:flex;align-items:center;gap:8px;color:#fff;font-size:var(--fs-sm);font-weight:600}
.cam-view__live::before{content:"";width:10px;height:10px;border-radius:50%;background:#e5484d}
/* QR login: NIM pad on the kiosk screen */
.nim-pad{display:flex;flex-direction:column;gap:var(--sp-3);width:26rem}
.nim-pad .input--nim{width:100%;min-height:72px;padding:0 var(--sp-4);font-size:2.25rem;letter-spacing:.14em;font-variant-numeric:tabular-nums;border:1px solid var(--c-ink)}
.nim-pad .keypad{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--sp-2)}
.nim-pad .keypad .btn{min-height:4.25rem;justify-content:center;font-size:var(--fs-2xl,1.75rem);font-weight:600}
.nim-pad .keypad .btn--fn{color:var(--c-text-muted)}
.nim-pad>.btn{justify-content:center}
.side__copy strong{color:#fff;font-weight:600}
/* Peminjam: Daftar NIM in a dialog (static mockup of the modal) */
.page-head__actions{display:flex;align-items:center;gap:var(--sp-4)}
.dlg-backdrop{position:fixed;inset:0;z-index:40;background:rgba(10,70,78,.45)}
.dialog--roster{position:fixed;inset:0;z-index:41;margin:auto;width:min(64rem,92vw);height:fit-content;max-height:90vh;overflow:auto}
.dialog__head{display:flex;align-items:center;justify-content:space-between;margin-bottom:var(--sp-4)}
.dialog__head h2{margin:0}
.dialog--roster p{font-size:var(--fs-sm);line-height:1.45}
.dialog__x{width:48px;height:48px;border:1px solid var(--c-hairline);background:none;font-size:28px;line-height:1;color:var(--c-ink);cursor:pointer}
/* QR login (v2): text link in the rack footer, credit row pushed right */
.rack__foot .rack__qr{margin-left:auto;margin-right:var(--sp-6);font-weight:700;text-decoration:underline;text-underline-offset:4px;color:var(--c-ink)}
.side__credit.credit--v2{flex-wrap:nowrap;gap:var(--sp-4);padding-top:0;border-top:0}
.credit--v2 .credit__label{flex:none}
.credit--v2 .credit__rule{flex:1 1 auto;min-width:var(--sp-6);border-top:1px solid var(--c-dark-3)}
.credit--v2 .credit__group{display:flex;align-items:center;gap:var(--sp-4)}
.credit--v2 .credit__logos img+img{padding-left:0;border-left:0}
.credit--v2 .credit__name{display:flex;flex-direction:column;line-height:1.3}
.credit--v2 .credit__name strong{font-weight:600;color:#fff}
/* admin: step 4 ID digital */
.nm-steps.nm-steps--four{grid-template-columns:repeat(4,minmax(0,1fr));column-gap:var(--sp-10,40px)}
.nm-steps--four .nm-step+.nm-step::before{left:calc(var(--sp-10,40px) / -2)}
.nm-frame--qr{background:var(--c-fill);color:var(--c-text-muted)}
.nm-frame--qr.is-live{display:flex;align-items:center;justify-content:center;background:#fff;border:1px solid var(--c-ink)}
.nm-frame--qr.is-live svg.qr-code{width:166px;height:166px;fill:none;stroke-width:1;stroke-linecap:butt;stroke-linejoin:miter}
.nm-frame--qr.is-ok{color:var(--c-ink);font-weight:600}
.nm-frame--qr.is-ok svg{stroke:var(--c-brand)}
.vid-pin{display:flex;align-items:baseline;justify-content:space-between;gap:var(--sp-3);padding:var(--sp-2) var(--sp-3);background:var(--c-fill);border-left:3px solid var(--c-accent)}
.vid-pin span{font-size:var(--fs-sm);color:var(--c-text-muted)}
.vid-pin strong{font-size:1.75rem;letter-spacing:.18em;font-variant-numeric:tabular-nums}
.vid-wait{color:var(--c-text-muted);font-size:var(--fs-sm)}
.nm-foot .reg-ok{color:var(--c-brand);font-weight:600}
@media (max-width:600px){
 .vid-pin{flex-direction:column;align-items:flex-start;gap:2px}
 .nm-foot .form__actions a{order:2;align-self:center}
 .pf-row .nm-frame--qr.is-live{width:150px;height:150px}
 .nm-frame--qr.is-live svg.qr-code{width:132px;height:132px}
 .vid-pin strong{font-size:1.375rem}
}
"""

LOCAL_FIX = "<style>*{animation:none!important;transition:none!important}</style>"


# ---------- kiosk (student) ----------
def kiosk_app():
    i, j = kdom.find('<div class="app">'), kdom.find("<dialog")
    s = kdom[i:j]
    # Drop the trailing </div>s that closed body-level wrappers? The slice ends inside body: keep up to </main></div>.
    return s[: s.rfind("</main>")] + "</main></div>"


def side_brand():
    m = re.search(r'<div class="brandbar">.*?</div>', kdom, re.S)
    return m.group(0)


def k_home(label="Tidak bawa KTM? Pindai QR"):
    s = kiosk_app()
    btn = f'<button type="button" class="btn btn--on-dark-secondary btn--lg qr-start">{label}</button>'
    return s.replace("lalu angkat KTM.</p>", "lalu angkat KTM.</p>" + btn, 1)


CREDIT2 = (
    '<div class="credit credit--dark side__credit credit--v2"><span class="credit__label">Developed with</span><span class="credit__rule" aria-hidden="true"></span>'
    '<span class="credit__group"><span class="credit__logos">'
    '<img src="/static/assets/Logo_ITB_white.png" alt="Institut Teknologi Bandung">'
    '<img src="/static/assets/Logo_Teknik_Fisika_white.png" alt="Teknik Fisika ITB"></span>'
    '<span class="credit__name"><strong>Lab Fabrikasi</strong><span>TF ITB</span></span></span></div>'
)


def qp(s):
    """QR login look: new credit row, eyebrow says QR login."""
    s = re.sub(r'<div class="credit credit--dark side__credit">.*?</div>', CREDIT2, s, 1, re.S)
    return s.replace('<p class="eyebrow">Pinjam tanpa KTM</p>', '<p class="eyebrow">QR login</p>')


def k_home_qp():
    s = qp(kiosk_app())
    return s.replace('<a class="rack__admin"', '<a class="rack__qr" href="#">QR login</a><a class="rack__admin"', 1)


def reg_done():
    s = reg_app()
    s = s.replace('<section class="reg-step" id="step-form">', '<section class="reg-step" id="step-form" hidden="">', 1)
    s = s.replace('id="registration-done" role="status" hidden="">', 'id="registration-done" role="status">', 1)
    return s.replace(
        "<h2>Mahasiswa terdaftar.</h2>",
        "<h2>Mahasiswa terdaftar.</h2><p>QR login sudah dikirim ke <strong>13323110@mahasiswa.itb.ac.id</strong>.</p>",
        1,
    )


KEYPAD = re.search(r'<div class="keypad">.*?</div>', rdom, re.S).group(0)
SDOM = open(os.path.join(os.path.dirname(sys.argv[1]), "students_dom.html")).read()
LOGIN_STEPS = [
    "Ketik NIM, lalu tekan <strong>Kirim QR</strong>.",
    "Buka email <strong>QR login Orbit</strong> di HP.",
    "Tunjukkan QR ke kamera kiosk.",
]


def side_qr(title, now, extra=""):
    lis = ""
    for n, t in enumerate(LOGIN_STEPS, 1):
        cls = ' class="is-done"' if n < now else (' class="is-now"' if n == now else "")
        lis += f"<li{cls}><span>{'✓' if n < now else n}</span><p>{t}</p></li>"
    return (
        f'<div class="side side--narrow">{side_brand()}<p class="eyebrow">QR login</p>'
        f'<h1 class="qr-title">{title}</h1><ol class="qr-steps">{lis}</ol>{extra}'
    )


def screen(state, side, main):
    s = qp(kiosk_app()).replace('data-state="idle"', f'data-state="{state}"', 1)
    a = s.find('<section class="screen screen--idle"')
    b = s.find("</section>", a) + len("</section>")
    return s[:a] + f'<section class="screen screen--session" data-screen="{state}">{side}{main}</section>' + s[b:]


def k_nim():
    side = side_qr("Ketik NIM Anda", 1) + (
        '<div class="side__bottom"><button type="button" class="btn btn--on-dark-secondary btn--lg btn--block">Batal</button></div></div>'
    )
    main = (
        '<div class="qr-main"><form class="nim-pad" autocomplete="off">'
        '<label class="field__label" for="qr-nim">NIM</label>'
        '<input class="input input--nim" id="qr-nim" type="text" inputmode="none" readonly value="133230">'
        f"{KEYPAD}"
        '<button type="submit" class="btn btn--primary btn--lg" disabled>Kirim QR</button></form></div>'
    )
    return screen("qr_nim", side, main)


def k_sent():
    side = side_qr(
        "Cek email di HP Anda",
        2,
        '<p class="side__copy">QR dikirim ke <strong class="num">13323018@mahasiswa.itb.ac.id</strong>.</p>',
    ) + (
        '<div class="side__bottom"><p class="side__countdown num">QR berlaku <strong>1.52</strong></p>'
        '<button type="button" class="btn btn--on-dark-secondary btn--lg btn--block">Batal</button></div></div>'
    )
    main = (
        '<div class="qr-main"><div class="cam-view" role="img" aria-label="Pratinjau kamera kiosk">'
        '<span class="cam-view__guide" aria-hidden="true"></span><span class="cam-view__live">Kamera</span></div>'
        '<p class="qr-cap">Belum masuk? Cek folder Junk, atau tekan Batal dan coba lagi.</p></div>'
    )
    return screen("qr_wait", side, main)


def students(toast=True, roster_open=False):
    """Peminjam, tab Mahasiswa: Daftar NIM moves out of the page into a dialog opened from the page head."""
    i = SDOM.find('<div class="app">')
    page = SDOM[i : SDOM.find("</main>", i)] + "</main></div>"
    a = page.find('<section class="section roster-section"')
    b = page.find("</section>", a) + len("</section>")
    roster = page[a:b]
    page = page[:a] + page[b:]
    page = page.replace(
        '<div class="page-head__actions">',
        '<div class="page-head__actions"><button type="button" class="btn btn--secondary">Daftar NIM</button>'
        '<a class="btn btn--primary" href="#">+ Daftar mahasiswa</a>',
        1,
    )
    if toast:
        page += '<div class="toasts"><div class="toast toast--ok">Dimas Pratama terdaftar.</div></div>'
    if roster_open:
        inner = roster[roster.find('<div class="roster">') : roster.rfind("</section>")]
        for k, v in (("total", "91"), ("registered", "3"), ("unregistered", "88")):
            inner = inner.replace(f'id="roster-{k}">–<', f'id="roster-{k}">{v}<')
        page += (
            '<div class="dlg-backdrop" aria-hidden="true"></div>'
            '<dialog class="dialog dialog--roster" open aria-labelledby="roster-dlg-title">'
            '<div class="dialog__head"><h2 id="roster-dlg-title">Daftar NIM</h2>'
            '<button type="button" class="dialog__x" aria-label="Tutup">×</button></div>'
            f"{inner}</dialog>"
        )
    return page


def k_rejected(title, sub, note="Kembali ke Home dalam 4 detik"):
    s = kiosk_app().replace('data-state="idle"', 'data-state="unknown_card"', 1)
    s = s.replace(
        '<div class="stack-sm" data-view="idle">',
        '<div class="stack-sm" data-view="idle" hidden>',
        1,
    )
    s = s.replace(
        '<div class="unknown" data-view="unknown_card" hidden="">',
        '<div class="unknown" data-view="unknown_card">',
        1,
    )
    s = re.sub(
        r'(<h1 class="hero" id="unknown-title">).*?(</h1>)',
        rf"\g<1>{title}\2",
        s,
        1,
        re.S,
    )
    s = re.sub(
        r'(<p class="hero-sub" id="unknown-sub">).*?(</p>)',
        rf"\g<1>{sub}\2",
        s,
        1,
        re.S,
    )
    return s.replace('id="unknown-ends"></span>', f'id="unknown-ends">{note}</span>', 1)


STEPS = [
    "Buka <strong>Microsoft Authenticator</strong>, tab Verified IDs.",
    "Ketuk ikon QR di kanan atas, lalu arahkan ke kode ini.",
    "Tekan <strong>Share</strong>.",
]


def k_qr(scanned=False):
    lis = ""
    for n, t in enumerate(STEPS, 1):
        cls = (' class="is-done"' if n < 3 else ' class="is-now"') if scanned else ""
        lis += f"<li{cls}><span>{'✓' if scanned and n < 3 else n}</span><p>{t}</p></li>"
    title = "Tekan Share di HP Anda" if scanned else "Pindai QR untuk mulai"
    over = f'<div class="qr-box__over">{CHECK}Sudah dipindai</div>' if scanned else ""
    left = "Menunggu Share…" if scanned else "QR berlaku <strong>52 detik</strong>"
    cap = (
        "Belum ada Share setelah 52 detik, QR batal sendiri."
        if scanned
        else "Kamera HP biasa juga bisa dicoba. Belum punya ID digital? <strong>Silakan bertemu Pak Indra.</strong>"
    )
    screen = (
        '<section class="screen screen--session" data-screen="qr">'
        f'<div class="side side--narrow">{side_brand()}'
        '<p class="eyebrow">Pinjam tanpa KTM</p>'
        f'<h1 class="qr-title">{title}</h1><ol class="qr-steps">{lis}</ol>'
        f'<div class="side__bottom"><p class="side__countdown num">{left}</p>'
        '<button type="button" class="btn btn--on-dark-secondary btn--lg btn--block">Batal</button></div></div>'
        f'<div class="qr-main"><div class="qr-box">{QR}{over}</div><p class="qr-cap">{cap}</p></div></section>'
    )
    s = kiosk_app().replace('data-state="idle"', 'data-state="qr"', 1)
    a = s.find('<section class="screen screen--idle"')
    b = s.find("</section>", a) + len("</section>")
    return s[:a] + screen + s[b:]


SCAN_STEPS = [
    "Buka email <strong>QR login Orbit</strong> di HP.",
    "Arahkan QR ke kamera, jarak sekitar 20 cm.",
    "Tunggu nama Anda muncul.",
]


def k_scan():
    lis = "".join(f"<li><span>{n}</span><p>{t}</p></li>" for n, t in enumerate(SCAN_STEPS, 1))
    screen = (
        '<section class="screen screen--session" data-screen="qr_scan">'
        f'<div class="side side--narrow">{side_brand()}'
        '<p class="eyebrow">Pinjam tanpa KTM</p>'
        f'<h1 class="qr-title">Tunjukkan QR ke kamera</h1><ol class="qr-steps">{lis}</ol>'
        '<div class="side__bottom"><p class="side__countdown num">Kamera aktif <strong>28 detik</strong></p>'
        '<button type="button" class="btn btn--on-dark-secondary btn--lg btn--block">Batal</button></div></div>'
        '<div class="qr-main"><div class="cam-view" role="img" aria-label="Pratinjau kamera kiosk">'
        '<span class="cam-view__guide" aria-hidden="true"></span><span class="cam-view__live">Kamera</span></div>'
        '<p class="qr-cap">Belum punya QR? <strong>Silakan bertemu Pak Indra.</strong></p></div></section>'
    )
    s = kiosk_app().replace('data-state="idle"', 'data-state="qr_scan"', 1)
    a = s.find('<section class="screen screen--idle"')
    b = s.find("</section>", a) + len("</section>")
    return s[:a] + screen + s[b:]


EMAIL = open(os.path.join(S, "email_body.html")).read()


def email():
    return EMAIL[EMAIL.find(">", EMAIL.find("<body")) + 1 : EMAIL.rfind("</body>")]


# ---------- admin registration ----------
def reg_app():
    i = rdom.find('<div class="app app--pushed">')
    j = rdom.find("</main>", i)
    return rdom[i:j] + "</main></div>"


NIM_MATCH = '<div class="nim-match"><strong>Dimas Pratama</strong><span class="sub num">13323110@mahasiswa.itb.ac.id</span></div>'


def reg(state):
    """state: ready (1-3 filled, before Daftar) | issuing (QR + PIN) | issued."""
    s = reg_app()
    s = s.replace('id="nim" name="nim"', 'id="nim" name="nim" value="13323110"')
    s = s.replace(
        '<div id="nim-match" role="status" aria-live="polite"></div>',
        f'<div id="nim-match" role="status" aria-live="polite">{NIM_MATCH}</div>',
    )
    # Step 2 and 3 done (photo kept as an empty frame: no real face in a mockup).
    s = re.sub(
        r'(<span class="nm-frame__empty" id="photo-empty">).*?(</span>)',
        rf"\g<1>{CHECK}Foto tersimpan\2",
        s,
        1,
        re.S,
    )
    s = re.sub(
        r'(<p id="photo-status"[^>]*>).*?(</p>)', r"\1Foto siap disimpan.\2", s, 1, re.S
    )
    s = re.sub(
        r'<button type="button" class="btn btn--secondary" id="photo-start"[^>]*>.*?</button>',
        '<button type="button" class="btn btn--secondary" id="photo-start">Ulangi foto</button>',
        s,
        1,
        re.S,
    )
    s = s.replace(
        'class="nm-frame nm-frame--card" id="card-frame"',
        'class="nm-frame nm-frame--card is-ready" id="card-frame"',
    )
    s = s.replace(
        '<span id="card-empty">Belum ada kartu</span>',
        '<span id="card-empty">KTM terbaca</span>',
    )
    s = re.sub(
        r'(<p id="nfc-status"[^>]*>).*?(</p>)', r"\1Kartu siap disimpan.\2", s, 1, re.S
    )
    s = s.replace('id="nfc-start">Baca kartu', 'id="nfc-start">Baca ulang')
    for sid in ("step-nim", "step-photo", "step-card"):
        s = re.sub(
            rf'<h2 class="reg-step__title[^"]*" id="{sid}">',
            f'<h2 class="reg-step__title is-done" id="{sid}">',
            s,
            1,
        )
    s = s.replace('<div class="nm-steps">', '<div class="nm-steps nm-steps--four">', 1)

    def title(cls=""):
        c = f"reg-step__title {cls}".strip()
        label = "QR pribadi" if state.startswith("qp") else 'ID digital <span class="opt">(opsional)</span>'
        return f'<h2 class="{c}" id="step-vid"><span class="reg-step__no"><span>4</span></span> {label}</h2>'

    if state == "qp-ready":
        frame = f'<div class="nm-frame nm-frame--qr"><span class="nm-frame__empty">{QR_ICON}Dikirim ke email setelah Daftar</span></div>'
        body = "<p>Untuk pinjam tanpa KTM: mahasiswa menunjukkan QR ini ke kamera kiosk.</p>"
        step4 = title()
    elif state == "qp-sent":
        frame = f'<div class="nm-frame nm-frame--qr is-live">{QR}</div>'
        body = (
            '<p class="reg-ok num" role="status">Terkirim ke 13323110@mahasiswa.itb.ac.id, 10.44.</p>'
            
            '<button type="button" class="btn btn--secondary">Kirim ulang</button>'
        )
        step4 = title("is-done")
    elif state == "ready":
        frame = f'<div class="nm-frame nm-frame--qr"><span class="nm-frame__empty">{QR_ICON}QR muncul setelah Daftar</span></div>'
        body = "<p>Untuk pinjam tanpa KTM: mahasiswa memindai QR di kiosk dengan Microsoft Authenticator.</p>"
        step4 = title()
    elif state == "issuing":
        frame = f'<div class="nm-frame nm-frame--qr is-live">{QR}</div>'
        body = (
            '<div class="vid-pin"><span>PIN, bacakan ke mahasiswa</span><strong class="num">482719</strong></div>'
            "<p>Mahasiswa: Authenticator › Verified IDs › pindai QR, isi PIN, tekan <strong>Add</strong>.</p>"
            '<p class="vid-wait num" role="status">Menunggu dipindai · berlaku 4.32</p>'
        )
        step4 = title("is-next")
    else:
        frame = f'<div class="nm-frame nm-frame--qr is-ok"><span class="nm-frame__empty">{CHECK}ID digital terpasang</span></div>'
        body = "<p>Terpasang di Authenticator milik Dimas, 10.44. Berlaku sampai akhir semester.</p>"
        step4 = title("is-done")
    sec = f'<section class="nm-step" id="vid-field">{step4}<div class="pf-row">{frame}<div>{body}</div></div></section>'
    s = re.sub(r'</div>(\s*<div class="nm-foot reg-submit">)', sec + r"</div>\1", s, 1)

    if state in ("ready", "qp-ready"):
        foot_msg, actions = (
            '<p class="reg-missing" id="form-missing">Lengkap.</p>',
            (
                '<a class="no-phone" href="#">Batal</a><button type="submit" class="btn btn--primary btn--lg" id="form-submit">Daftar</button>'
            ),
        )
    else:
        foot_msg = '<p class="reg-ok" id="form-missing">Mahasiswa terdaftar. KTM sudah bisa dipakai.</p>'
        if state == "qp-sent":
            foot_msg = foot_msg.replace("KTM sudah", "KTM dan QR sudah")
        actions = (
            ('<a href="#">Lewati</a>' if state == "issuing" else "")
            + f'<button type="button" class="btn btn--primary btn--lg"{" disabled" if state == "issuing" else ""}>Selesai</button>'
        )
    s = re.sub(
        r'<p class="reg-missing" id="form-missing"[^>]*>.*?</p>', foot_msg, s, 1, re.S
    )
    s = re.sub(
        r'(<div class="nm-foot reg-submit">.*?<div class="form__actions">).*?(</div>\s*</div>)',
        rf"\g<1>{actions}\2",
        s,
        1,
        re.S,
    )
    if state not in ("ready", "qp-ready"):
        s = s.replace("Foto siap disimpan.", "Foto tersimpan.").replace("Kartu siap disimpan.", "Kartu tersimpan.")
    if state != "ready":  # saved: step 1-3 inputs and buttons are locked
        s = s.replace('id="photo-start">', 'id="photo-start" disabled>').replace(
            'id="nfc-start">', 'id="nfc-start" disabled>'
        )
    return s


HP_H = 1362
HP_QP = 1234
EMAIL_H = 838
BOARDS = [  # stem, w, h, title, kind, render
    ("KioskQPHome", 1360, 768, "Station · 1 Home, link QR login", "k", k_home_qp),
    ("KioskQPNim", 1360, 768, "Station · 2 Ketik NIM", "k", k_nim),
    ("KioskQPSent", 1360, 768, "Station · 3 QR dikirim, tunjukkan ke kamera", "k", k_sent),
    ("KioskQPBelum", 1360, 768, "Station · NIM belum terdaftar", "k",
     lambda: qp(k_rejected("NIM belum terdaftar", "Silakan hubungi Pak Indra untuk mendaftar."))),
    ("KioskQPDitolak", 1360, 768, "Station · QR tidak berlaku", "k",
     lambda: qp(k_rejected("QR tidak berlaku", "QR sudah dipakai atau kedaluwarsa. Ketuk QR login lagi."))),
    ("KioskDaftarRedirect", 1360, 768, "Station · setelah Daftar: kembali ke Peminjam", "a", students),
    ("KioskPeminjamNIM", 1360, 768, "Station · Peminjam, popup Daftar NIM", "a", lambda: students(False, True)),
    ("EmailQP", 560, EMAIL_H, "Email · QR login", "e", email),
    ("KioskQRHome", 1360, 768, "Station · Home, tombol Pindai QR", "k", k_home),
    ("KioskQRPindai", 1360, 768, "Station · QR siap dipindai", "k", k_qr),
    (
        "KioskQRShare",
        1360,
        768,
        "Station · QR sudah dipindai, tunggu Share",
        "k",
        lambda: k_qr(True),
    ),
    (
        "KioskQRDitolak",
        1360,
        768,
        "Station · ID digital ditolak",
        "k",
        lambda: k_rejected(
            "ID digital tidak dikenali",
            "Silakan bertemu Pak Indra untuk mendaftarkan ID digital.",
        ),
    ),
    (
        "KioskDaftarVID1",
        1360,
        768,
        "Station · Daftar mahasiswa, sebelum Daftar",
        "a",
        lambda: reg("ready"),
    ),
    (
        "KioskDaftarVID2",
        1360,
        768,
        "Station · Daftar mahasiswa, QR ID digital",
        "a",
        lambda: reg("issuing"),
    ),
    (
        "KioskDaftarVID3",
        1360,
        768,
        "Station · Daftar mahasiswa, ID digital terpasang",
        "a",
        lambda: reg("issued"),
    ),
    (
        "HPDaftarVID",
        390,
        HP_H,
        "HP · Daftar mahasiswa, QR ID digital",
        "a",
        lambda: reg("issuing"),
    ),
]


def css(files, fonts_local):
    out = []
    for f in files:
        t = open(REPO + "css/" + f).read()
        for name, blob in FONTS.items():
            t = t.replace(
                "../fonts/" + name, (REPO + "fonts/" + name) if fonts_local else blob
            )
        out.append(t.replace("html[data-variant] ", "html "))
    return "\n".join(out)


def assets(html, local):
    def sub(m):
        path = m.group(1).split("?")[0]
        if local:
            return REPO + path[len("/static/") :]
        return BLOBS[os.path.basename(path)]

    return re.sub(r'(/static/[^"\')\s]+)', sub, html)


def main():
    os.makedirs(os.path.join(S, "site"), exist_ok=True)
    os.makedirs(os.path.join(S, "root/project"), exist_ok=True)
    bundles = {
        "k": ["tokens.css", "ui.css", "kiosk.css"],
        "a": ["tokens.css", "ui.css", "pages.css", "phone-native.css"],
        "e": [],
    }
    for k, files in bundles.items():
        open(os.path.join(S, f"site/{k}.css"), "w").write(css(files, True))
        open(os.path.join(S, f"{k}-bundle.css"), "w").write(css(files, False))
    for name, w, h, title, kind, fn in BOARDS:
        body = fn()
        size = f"width: {w}px; height: {h}px; overflow: hidden" if w > 600 else f"width: {w}px"
        wrap = f'<div class="{"on-kiosk" if w > 600 else "board-hp"}" style="{size}">'
        open(os.path.join(S, "site", name + ".html"), "w").write(
            '<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<link rel="stylesheet" href="{kind}.css"><style>body{{margin:0}}{EXTRA}</style>{LOCAL_FIX}</head><body>{wrap}{assets(body, True)}</div></body></html>'
        )
        if not BLOBS:
            continue
        link = "" if kind == "e" else '<link rel="stylesheet" href="' + BLOBS[kind + "-bundle.css"] + '">\n'
        open(os.path.join(S, "root/project", name + ".dc.html"), "w").write(
            f'<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n<script src="./support.js"></script>\n'
            f'{link}</head>\n<body>\n<x-dc>\n<helmet>\n<style>\nbody{{margin:0}}\na{{color:#0a464e}}a:hover{{color:#062f34}}\n{EXTRA}\n</style>\n</helmet>\n'
            f"{wrap}\n{assets(body, False)}\n</div>\n</x-dc>\n"
            f'<script type="text/x-dc" data-dc-script data-props=\'{{"$preview":{{"width":{w},"height":{h}}}}}\'>\nclass Component extends DCLogic {{\n  renderVals() {{\n    return {{}};\n  }}\n}}\n</script>\n</body>\n</html>\n'
        )


main()
