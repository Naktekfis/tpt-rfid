"""R2 Peminjam & daftar mockups: registration with the mandatory Hubungkan HP step, Peminjam list, Kelola, NFC copy fixes.

Reuses the nfc group's helpers, illustration and CSS (exec of ../nfc/gen.py without its main()).
Writes site/<Board>.html (local preview) and root/project/<Board>.dc.html (canvas artboard).
Phone boards that scroll are measured with headless Chrome and get their real height.
usage: python3 gen.py
"""

import json
import os
import re
import subprocess
import sys

sys.path.insert(0, "/tmp/claude-1000/s/109157734027/scratchpad/pylib")
import segno  # noqa: E402  (scratch install, mockup only)

S = os.path.dirname(os.path.abspath(__file__))
NFC = os.path.join(S, "..", "nfc", "gen.py")
src = open(NFC).read().rsplit("\nmain()", 1)[0]
ns = {"__file__": NFC, "__name__": "nfc"}
exec(compile(src, NFC, "exec"), ns)
g = globals()
for k in (
    "REPO EXTRA ill card_svg mini_card ptop tabbar credit pushed stage count bar CHEV CARD_ICON PHONE_ICON "
    "OK NOW TODO INFO LIST_ICON ORBIT ITB TF TEAL TEAL2 TEAL3 GOLD CREAM INK css assets"
).split():
    g[k] = ns[k]
_assets0 = assets
def cp(s):  # round 6 copy: Ringkasan -> Home, pindai -> scan
    for a, b in (("memindai", "men-scan"), ("dipindai", "di-scan"), ("pemindaian", "scan"), ("Pindai", "Scan"), ("pindai", "scan")):
        s = s.replace(a, b)
    return re.sub(r"Ringkasan(?! hari ini| periode)", "Home", s)


def assets(html, local):  # noqa: F811
    return _assets0(cp(html), local)


NFC_EXTRA = EXTRA  # noqa: F821
BLOBS = dict(ns["BLOBS"])

BACK = '<span aria-hidden="true">‹</span> Kembali'
# "Now" marker: a gold dot that breathes inside a faint ring (was a static dashed arc that read as a stuck spinner).
NOW = (
    f'<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8" fill="none" stroke="{GOLD}" stroke-width="1.5" opacity=".45"/>'  # noqa: F821
    f'<circle class="nb-dot" cx="10" cy="10" r="4" fill="{GOLD}"/></svg>'  # noqa: F821
)
ns["NOW"] = NOW


def ptop(title, left=None, action="", sub=""):
    """Round 4 title bar. left: None/"" empty slot, "back" = ‹ Kembali, "logo" = Orbit (Ringkasan only), else text (Batal)."""
    if left == "logo":
        lft = f'<img class="orbit" src="{ORBIT}" alt="Orbit" width="246" height="73">'  # noqa: F821
    elif left:
        lft = f'<a class="topbar__back" href="#">{BACK if left == "back" else left}</a>'
    else:
        lft = ""
    s = f'<small class="ptop__sub">{sub}</small>' if sub else ""
    return (
        f'<header class="topbar topbar--admin ptop"><span class="ptop__left">{lft}</span>'
        f'<span class="ptop__title"><b>{title}</b>{s}</span><span class="ptop__right">{action}</span></header>'
    )


def pushed(title, body, actions, left="Batal", sub=""):
    return (
        f'<div class="app app--pushed">{ptop(title, left, sub=sub)}<main class="app-main"><div class="page page--admin">'
        f"{body}</div></main>{actions}</div>"
    )


_ill = ns["ill"]


def ill(state):
    """nfc illustration with round-4 motion: reading = progress ring in steps, done = check pops in once."""
    s = _ill(state)
    if state == "reading":
        s = re.sub(
            r'<g fill="none" stroke="#EEB23A" stroke-linecap="round"><circle cx="(\d+)" cy="(\d+)" r="58".*?</g>',
            lambda m: (
                f'<g fill="none" transform="rotate(-90 {m[1]} {m[2]})"><circle cx="{m[1]}" cy="{m[2]}" r="58" stroke="#2A5F66" stroke-width="2"/>'
                f'<circle class="nb-prog" cx="{m[1]}" cy="{m[2]}" r="58" stroke="#EEB23A" stroke-width="3" pathLength="100" stroke-dasharray="100" stroke-dashoffset="34"/></g>'
            ),
            s,
        )
    elif state == "done":
        s = re.sub(
            r'(<circle cx="\d+" cy="\d+" r="24" fill="#EEB23A"/>.*?)</svg>$',
            r'<g class="nb-pop">\1</g></svg>',
            s,
        )
    return s


ns.update(ptop=ptop, pushed=pushed, ill=ill)
g["ill"] = ill

# Placeholder link: a real, scannable QR that leads nowhere.
QR = segno.make("https://orbit.example.invalid/t/8F3K2QX7", error="m").svg_inline(
    scale=8, border=0, dark="#0b1f22", omitsize=True
)
QR = QR.replace(
    "<svg ", '<svg class="tq-code" role="img" aria-label="QR Hubungkan HP" ', 1
)

R2 = r"""
/* ---- round 4: phone title bar, text-first (left: Kembali/Batal or empty, centre: title + optional subtitle, right: one text action) ---- */
html .ptop{grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;gap:8px;height:52px;padding:0 16px;background:#fff;color:var(--c-ink);border-bottom:1px solid var(--c-hairline)}
html .ptop__left,html .ptop__right,html .ptop__left:has(.topbar__back){align-self:center;padding-bottom:0}
html .ptop__title{align-self:center;display:flex;flex-direction:column;align-items:center;max-width:13rem;padding:0;color:var(--c-ink);font-size:17px;font-weight:600;line-height:1.2;text-align:center}
html .ptop__title b,html .ptop__sub{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
html .ptop__title b{font-weight:600}
html .ptop__sub{font-size:12px;font-weight:400;line-height:1.3;color:var(--c-text-muted)}
html .ptop .topbar__back,html .ptop__left .topbar__back{display:inline-flex;align-items:center;gap:5px;min-height:44px;color:var(--c-brand);font-size:16px;font-weight:400;line-height:1}
html .ptop .topbar__back span{font-size:24px;line-height:1;margin:-3px 0 0}
html .ptop .ptop__action{min-height:44px;color:var(--c-brand);font-size:16px;font-weight:600}
html .ptop .topbar__back:hover,html .ptop .ptop__action:hover{color:var(--c-brand-hover,#062f34)}
/* ---- round 4: motion. Calm, one purpose each, ease-out, off for reduced motion ---- */
.nb-ill .ripple.r2{opacity:.35}.nb-ill .ripple.r3{opacity:.18}
.nb-live{display:inline-flex;align-items:center;gap:10px}
.nb-live svg{flex:none;width:20px;height:20px}
@media (prefers-reduced-motion:no-preference){
 .nb-ill .card-move{animation:nb-settle 3s var(--nb-ease) infinite}
 .nb-ill .ripple.r1{animation:nb-ring 3s var(--nb-ease) infinite}
 .nb-ill .ripple.r2,.nb-ill .ripple.r3{animation:none}
 .nb-ill .nb-prog{animation:nb-prog 2.4s var(--nb-ease) both}
 .nb-ill .nb-pop,.nb-pop{transform-box:fill-box;transform-origin:center;animation:nb-pop .32s var(--nb-ease) both}
 .nb-dot{animation:nb-breathe 1.6s ease-in-out infinite}
 .nb-bar i{transform-origin:left;animation:nb-drain 90s linear both}
 .nb-bar.tq i{animation:nb-drain 14s linear infinite}
}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
@keyframes nb-settle{0%{transform:translate(0,0);opacity:0}5%{opacity:1}13%,82%{transform:translate(-26px,-30px);opacity:1}92%,100%{transform:translate(-26px,-30px);opacity:0}}
@keyframes nb-ring{0%{transform:scale(1);opacity:.9}60%,100%{transform:scale(2.5);opacity:0}}
@keyframes nb-prog{0%{stroke-dashoffset:100}10%,45%{stroke-dashoffset:67}55%,100%{stroke-dashoffset:34}}
@keyframes nb-pop{from{transform:scale(.6);opacity:0}to{transform:scale(1);opacity:1}}
@keyframes nb-breathe{0%,100%{opacity:1}50%{opacity:.35}}
@keyframes nb-drain{from{transform:scaleX(1)}to{transform:scaleX(0)}}
.board-hp.auto,.board-hp.auto .app,.board-hp.auto .app-main{height:auto!important;min-height:844px!important;overflow:visible!important}
.board-st{position:relative;width:1360px;height:768px;overflow:hidden;background:#fff}
.app--pushed .page{padding-bottom:132px}
.app-main,[data-view]{animation:none!important}
.pf-row .nm-frame--ok small{display:none}
.pf::after{content:"";display:block;height:150px}
.opt{font-weight:400;color:var(--c-text-muted)}
.req{margin-left:6px;padding:1px 6px;border:1px solid var(--c-ink);font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;vertical-align:2px}
/* ---- station form: four step columns ---- */
.r2-steps{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));column-gap:40px;border-top:1px solid var(--c-ink)}
.r2-steps .nm-step+.nm-step::before{left:-20px}
.nm-frame{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;width:100%;height:180px;background:var(--c-dark-2);color:var(--c-on-dark-subtle);font-size:14px;text-align:center}
.nm-frame--card{background:var(--c-fill);color:var(--c-text-muted)}
.nm-frame>svg{width:52px;height:52px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
.nm-frame--photo{overflow:hidden;justify-content:flex-end}
.nm-frame--photo{background:var(--c-dark-2)}
.nm-frame>svg.pt{width:120px;height:150px;stroke:none}
.nm-frame--photo small{position:absolute;left:10px;bottom:8px;color:var(--c-on-dark-muted);font-size:12px}
.nm-frame--hp{background:var(--c-fill);color:var(--c-text-muted)}
.nm-frame--ok{background:#fff;border:1px solid var(--c-ink);color:var(--c-ink);font-weight:600;font-size:17px}
.nm-frame--ok svg{stroke:var(--c-brand)}
.nm-frame--ok small{font-size:13px;font-weight:400;color:var(--c-text-muted);text-align:center}
.nm-step .btn--primary{align-self:flex-start}
.nm-step .nb-textbtn{align-self:flex-start;min-height:40px}
.nm-foot .reg-ok{color:var(--c-brand);font-weight:600}
.r2-nm .field{gap:2px}
.r2-nm .field__label{font-size:14px}
.on-kiosk .r2-nm .input{min-height:48px;height:48px}
.on-kiosk .r2-nm .seg>button{min-height:48px}
.seg{display:flex}
.seg>button{flex:1 1 0;min-height:48px;margin-left:-1px;border:1px solid var(--c-text-subtle);background:#fff;color:var(--c-ink);font:600 16px/1 var(--font-sans)}
.seg>button:first-child{margin-left:0}
.seg>button[aria-checked="true"]{position:relative;background:var(--c-ink);border-color:var(--c-ink);color:#fff}
/* ---- phone form ---- */
.pf .m-sec{display:flex;flex-direction:column;gap:12px;padding:16px 0;border-top:8px solid var(--c-fill);margin:0 -16px;padding-left:16px;padding-right:16px}
.pf .m-sec:first-child{border-top:0}
.pf-h{display:flex;align-items:center;gap:10px;margin:0;font-size:17px;font-weight:700;color:var(--c-ink)}
.pf-h .reg-step__no{width:24px;height:24px;font-size:13px}
.pf .field{display:flex;flex-direction:column;gap:6px}
.pf .field .input{width:100%;min-height:44px}
.pf-row{display:flex;gap:14px;align-items:center}
.pf-row .nm-frame{flex:none;width:104px;height:120px;gap:6px;font-size:12px;text-align:center}
.pf-row .nm-frame>svg{width:34px;height:34px}
.pf-row .nm-frame>svg.pt{width:84px;height:105px}
.pf-row>div{display:flex;flex-direction:column;gap:10px;min-width:0}
.pf-row p{margin:0;font-size:14px;line-height:1.45;color:var(--c-ink)}
.pf-row .btn{min-height:44px}
.pf-row .nm-frame--ok{font-size:14px}
.pf-bar{position:absolute;left:0;right:0;bottom:0;z-index:5;padding:12px 16px 20px;background:#fff;border-top:1px solid var(--c-hairline)}
.pf-bar p{margin:0 0 8px;font-size:13px;color:var(--c-text-muted)}
.pf-bar p.reg-ok{color:var(--c-brand);font-weight:600}
.pf-bar .btn{width:100%;min-height:52px;font-size:17px}
/* ---- Hubungkan HP: QR on the teal stage ---- */
.tq-box{display:inline-block;padding:14px;background:#fff;line-height:0}
.tq-box svg.tq-code{width:208px;height:208px}
.tq-ok{display:grid;place-items:center;width:236px;height:236px;margin:0 auto}
.tq-ok svg{width:132px;height:132px}
.nb-stage .tq-box{margin:6px auto 4px}
.tq-live{display:inline-flex;align-items:center;gap:8px;margin-top:12px;color:var(--c-on-dark-soft);font-size:13px}
.tq-live::before{content:"";width:8px;height:8px;background:var(--c-accent)}
/* round 5: operator tool, not a student hero. Smaller stage title on the QR screens */
.tq-stage .nb-stage__title{font-size:18px;font-weight:600}
.st-tq .tq-stage .nb-stage__title{font-size:20px}
/* round 5: survive Android text scaling (~130%): no fixed heights around text */
html .ptop{height:auto;min-height:52px;padding-top:4px;padding-bottom:4px}
html .ptop__title b{white-space:normal;text-wrap:balance}
.nb-chips__row .chip{height:auto;min-height:40px;padding-top:6px;padding-bottom:6px}
.pf-row .nm-frame{height:auto;min-height:120px}
.nb-who em{white-space:normal;text-align:right}
/* station dialog */
.st-scrim{position:absolute;inset:0;z-index:40;background:rgb(10 70 78 / .45)}
.st-dlg{position:absolute;z-index:41;left:50%;top:96px;transform:translateX(-50%);width:1040px;background:#fff;border:1px solid var(--c-ink)}
.st-dlg__head{display:flex;align-items:center;gap:16px;padding:16px 24px;border-bottom:1px solid var(--c-hairline)}
.st-dlg__head h2{margin:0;font-size:22px}
.st-dlg__head .dialog__close{margin-left:auto}
.st-tq{display:grid;grid-template-columns:420px minmax(0,1fr)}
.st-tq .nb-stage{margin:0;padding:24px 24px 24px}
.st-tq .tq-box svg.tq-code{width:300px;height:300px}
.st-tq .tq-ok{width:328px;height:328px}
.st-tq__side{display:flex;flex-direction:column;padding:8px 32px 24px}
.st-tq__side .nb-steps li{font-size:17px}
.st-tq__side .nb-who strong{font-size:18px}
.st-tq__foot{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-top:auto;padding-top:16px;border-top:1px solid var(--c-hairline)}
.st-tq__foot p{margin:0;color:var(--c-text-muted);font-size:15px}
.wait{display:inline-flex;align-items:center;gap:10px;font-weight:600;color:var(--c-ink)}
.wait svg{width:20px;height:20px}
.nb-actions--status{flex-direction:row;align-items:center;justify-content:center;min-height:76px;font-size:15px}
/* student phone: linked page */
.stu{display:flex;flex-direction:column;min-height:844px;padding:20px 20px 28px;background:#fff}
.stu .orbit-s{height:24px;width:auto;align-self:flex-start}
.stu__body{flex:1;display:flex;flex-direction:column;justify-content:center;gap:12px;text-align:left}
.stu__ok{display:grid;place-items:center;width:72px;height:72px;background:var(--c-brand)}
.stu__ok svg{width:40px;height:40px}
.stu h1{margin:12px 0 0;font-size:28px;line-height:1.2;color:var(--c-ink);text-wrap:balance}
.stu .who{padding:12px 14px;border-left:3px solid var(--c-ink);background:var(--c-fill)}
.stu .who strong{display:block;font-size:18px}
.stu .who span{font-size:14px;color:var(--c-text-muted);font-variant-numeric:tabular-nums}
.stu p{margin:0;font-size:16px;line-height:1.5;color:var(--c-ink)}
.stu .muted{color:var(--c-text-muted);font-size:14px}
/* ---- Peminjam ---- */
.r2-list li{grid-template-columns:minmax(0,1fr) auto 20px}
.mk{display:flex;gap:6px}
.mk i{display:grid;place-items:center;width:28px;height:28px;border:1px solid var(--c-ink);color:var(--c-ink)}
.mk i svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.mk i.off{border:1px dashed var(--c-hairline);color:var(--c-hairline)}
.mk i.warn{border:1px solid var(--c-warn);color:var(--c-warn)}
.st-chips{display:flex;gap:8px;align-items:flex-end}
.on-kiosk .st-chips .chip{height:55px;padding:0 18px;border:1px solid var(--c-hairline);background:#fff;color:var(--c-ink);font:600 16px/1 var(--font-sans);white-space:nowrap}
.on-kiosk .st-chips .chip[aria-pressed="true"]{background:var(--c-ink);border-color:var(--c-ink);color:#fff}
.st-tools{display:flex;gap:16px;align-items:center;margin-bottom:12px}
.st-tools .input{flex:1}
.tbl-hp{display:inline-flex;align-items:center;gap:8px;font-weight:600}
.tbl-hp svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.on-kiosk .table td,.on-kiosk .table th{padding-top:10px;padding-bottom:10px}
.st-sec-head{display:flex;align-items:baseline;justify-content:space-between;margin:0 0 12px}
.st-sec-head span{color:var(--c-text-muted);font-size:15px}
.on-kiosk .page-head{margin-bottom:16px}
.on-kiosk .atabs{margin-bottom:16px}
/* station Kelola dialog */
.st-kel{width:560px;top:120px}
.st-kel .nb-sheet__head{padding:16px 24px;border-bottom:1px solid var(--c-hairline)}
.st-kel .nb-menu{margin:0}
.st-kel .nb-menu li{min-height:68px;padding:8px 24px}
.st-kel .nb-menu li b{font-size:18px}
.st-kel .nb-menu li span{font-size:14px}
.nb-menu li .st{font-size:12px;font-weight:600;color:var(--c-brand)}
.nb-menu li.row2{flex-direction:row;align-items:center;justify-content:space-between;gap:12px}
.nb-menu li.row2>div{display:flex;flex-direction:column;min-width:0}
.nb-who-head{grid-template-columns:48px minmax(0,1fr)}
.nb-who-head .nb-ava{display:grid;place-items:center;width:48px;height:48px;background:var(--c-fill);color:var(--c-ink);font-weight:700}
.nb-menu li.dim b{color:var(--c-text-subtle)}
"""

FACE = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="9" r="4"></circle><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"></path></svg>'
CARD = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="6" width="13" height="12"></rect><path d="M19 9a5 5 0 0 1 0 6M21.5 7a8.5 8.5 0 0 1 0 10"></path></svg>'
PHONE = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="2.5" width="12" height="19" rx="2.5"></rect><path d="M10.5 5.5h3"></path></svg>'
PHONE_OK = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="2.5" width="12" height="19" rx="2.5"></rect><path d="M9 12l2.2 2.2L15.5 10"></path></svg>'
CARD_S = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="6" width="18" height="12" rx="1.5"></rect><path d="M6.5 10h4v3h-4z"></path></svg>'
PORTRAIT = (
    f'<svg class="pt" viewBox="0 0 120 150" aria-hidden="true"><rect width="120" height="150" fill="{TEAL3}"/>'  # noqa: F821
    f'<circle cx="60" cy="58" r="26" fill="{CREAM}" opacity=".85"/><path d="M14 150c4-34 24-50 46-50s42 16 46 50z" fill="{CREAM}" opacity=".85"/></svg>'  # noqa: F821
)
SPIN = NOW
BIG_OK = f'<svg class="nb-pop" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="30" fill="{GOLD}"/><path d="M18 33l9 9 19-20" fill="none" stroke="{INK}" stroke-width="5" stroke-linecap="square"/></svg>'  # noqa: F821

MHS = ("Dimas Pratama", "13323110", "13323110@mahasiswa.itb.ac.id", "DP")
NM = ("Dr. Hendra Wijaya", "Dosen", "hendra.w@itb.ac.id", "HW")
LINKED = "Android · Chrome · 10.41"


def who2(name, sub, ini, tag, ok=False):
    return (
        f'<div class="nb-who"><span class="nb-ava" aria-hidden="true">{ini}</span>'
        f'<div><strong>{name}</strong><span>{sub}</span></div><em class="{"ok" if ok else ""}">{tag}</em></div>'
    )


def k_header(here="Peminjam", open_group=None):
    groups = {
        "Alat": ["Alat di rak", "Tambah alat"],
        "Peminjam": ["Peminjam", "Daftar mahasiswa", "Daftar non-mahasiswa"],
        "Lainnya": ["Riwayat", "Analitik", "Keamanan", "Perekaman UHF"],
    }
    nav = "".join(
        f'<details class="knav__item{" is-current" if gname == "Peminjam" else ""}"{" open" if gname == open_group else ""}><summary>{gname}</summary><div class="knav__panel">'
        + "".join(
            f'<a href="#"{" aria-current=" + chr(34) + "page" + chr(34) if n == here else ""}>{n}</a>'
            for n in items
        )
        + "</div></details>"
        for gname, items in groups.items()
    )
    return (
        f'<header class="topbar topbar--admin topbar--kiosk"><a class="topbar__brand kbrand" href="#"><img class="orbit" src="{ORBIT}" alt="Orbit" width="246" height="73"></a>'  # noqa: F821
        f'<nav class="knav" aria-label="Menu admin">{nav}</nav><span class="topbar__clock num">10.42</span>'
        '<a class="btn btn--danger topbar__exit" href="#">Keluar</a></header>'
    )


def st_page(body, here="Peminjam", overlay=""):
    return (
        f'<div class="app on-kiosk">{k_header(here)}<main class="app-main"><div class="page page--admin">'
        f'<a class="pback no-phone" href="#"><span aria-hidden="true">‹</span> Kembali</a>{body}</div></main></div>{overlay}'
    )


def h_step(no, title, cls="", phone=False):
    hc = "pf-h reg-step__title" if phone else "reg-step__title"
    return f'<h2 class="{hc} {cls}"><span class="reg-step__no"><span>{no}</span></span> {title}</h2>'


# ---------------------------------------------------------------- registration form
def step1(kind, phone):
    if kind == "mhs":
        n, nim, mail, _ = MHS
        mode = 'inputmode="numeric"' if phone else 'inputmode="none" readonly'
        return (
            '<div class="field"><label class="visually-hidden" for="nim">NIM</label>'
            f'<input class="input input--nim" id="nim" type="text" maxlength="8" {mode} value="{nim}"></div>'
            f'<div class="nim-match" role="status"><strong>{n}</strong><span class="sub num">{mail}</span></div>'
            '<p class="field__hint">Nama dan email dari Daftar NIM.</p>'
        )
    seg = "".join(
        f'<button type="button" role="radio" aria-checked="{str(o == "Dosen").lower()}">{o}</button>'
        for o in ("Dosen", "Tendik", "Lain-lain")
    )
    return (
        f'<div class="field"><span class="field__label" id="kat">Kategori</span><div class="seg" role="radiogroup" aria-labelledby="kat">{seg}</div></div>'
        f'<div class="field"><label class="field__label" for="nm-n">Nama lengkap</label><input class="input" id="nm-n" value="{NM[0]}"></div>'
        f'<div class="field"><label class="field__label" for="nm-e">Email</label><input class="input" id="nm-e" type="email" value="{NM[2]}"></div>'
        '<div class="field"><label class="field__label" for="nm-u">Unit</label><input class="input" id="nm-u" value="KK Instrumentasi dan Kontrol"></div>'
    )


def frame_photo():
    return f'<span class="nm-frame nm-frame--photo">{PORTRAIT}</span>'


def frame_card(done=True):
    if done:
        return f'<span class="nm-frame nm-frame--ok">{CARD}Kartu terbaca ✓<small>•• •• 7C 21</small></span>'
    return f'<span class="nm-frame nm-frame--card">{CARD}Belum ada kartu</span>'


def frame_hp(linked):
    if linked:
        return f'<span class="nm-frame nm-frame--ok">{PHONE_OK}HP terhubung ✓<small>{LINKED}</small></span>'
    return f'<span class="nm-frame nm-frame--hp">{PHONE}Belum terhubung</span>'


def form_texts(kind, linked):
    first = MHS[0].split()[0] if kind == "mhs" else "Pak Hendra"
    hp_p = (
        f"HP {first} terhubung, passkey Orbit tersimpan di HP-nya. {first} bisa pinjam lewat QR login di station."
        if linked
        else f"Minta {first} memindai QR dengan kamera HP-nya, tanpa aplikasi. HP-nya harus memakai kunci layar."
    )
    hp_btn = (
        '<button type="button" class="nb-textbtn">Hubungkan ulang</button>'
        if linked
        else '<button type="button" class="btn btn--primary">Hubungkan HP</button>'
    )
    foot = (
        '<p class="reg-ok">Lengkap: 4 dari 4 langkah.</p>'
        if linked
        else f"<p>3 dari 4 langkah. Tinggal hubungkan HP {first}.</p>"
    )
    return hp_p, hp_btn, foot


def card_p(kind):
    first = MHS[0].split()[0] if kind == "mhs" else "Pak Hendra"
    return f"Kartu {first} terbaca. {first} bisa pinjam di station cukup dengan menempelkan kartu."


def st_form(kind, linked, overlay=""):
    title = "Daftar mahasiswa" if kind == "mhs" else "Daftar non-mahasiswa"
    hp_p, hp_btn, foot = form_texts(kind, linked)
    dis = "" if linked else " disabled"
    body = (
        f'<form class="form" autocomplete="off" novalidate><div class="page-head nm-head"><div><h1>{title}</h1></div></div>'
        f'<div class="r2-steps{" r2-nm" if kind != "mhs" else ""}">'
        f'<div class="nm-step">{h_step(1, "NIM" if kind == "mhs" else "Data diri", "is-done")}{step1(kind, False)}</div>'
        f'<div class="nm-step">{h_step(2, "Foto wajah", "is-done")}{frame_photo()}<p>Foto tersimpan.</p><button type="button" class="nb-textbtn">Ulangi foto</button></div>'
        f'<div class="nm-step">{h_step(3, "Kartu", "is-done")}{frame_card()}'
        f'<p>{card_p(kind)}</p><button type="button" class="nb-textbtn">Baca ulang</button></div>'
        f'<div class="nm-step">{h_step(4, "Hubungkan HP", "is-done" if linked else "is-next")}{frame_hp(linked)}'
        f"<p>{hp_p}</p>{hp_btn}</div></div>"
        f'<div class="nm-foot">{foot}<div class="form__actions"><a href="#">Batal</a>'
        f'<button type="submit" class="btn btn--primary btn--lg"{dis}>Daftar</button></div></div></form>'
    )
    return st_page(body, title, overlay)


def hp_form(kind, linked, scroll=0):
    title = "Daftar mahasiswa" if kind == "mhs" else "Daftar non-mahasiswa"
    hp_p, hp_btn, foot = form_texts(kind, linked)
    dis = "" if linked else " disabled"

    def sec(no, t, cls, inner):
        return f'<section class="m-sec">{h_step(no, t, cls, True)}{inner}</section>'

    # scroll: the board shows the page scrolled by this many px; the Daftar bar floats above it.
    st = f' style="margin-top:-{scroll}px"' if scroll else ""
    body = (
        f'<form class="form pf" autocomplete="off" novalidate{st}>'
        + sec(1, "NIM" if kind == "mhs" else "Data diri", "is-done", step1(kind, True))
        + sec(
            2,
            "Foto wajah",
            "is-done",
            f'<div class="pf-row">{frame_photo()}<div><p>Foto tersimpan.</p><button type="button" class="btn btn--secondary">Ulangi foto</button></div></div>',
        )
        + sec(
            3,
            "Kartu",
            "is-done",
            f'<div class="pf-row">{frame_card()}<div><p>{card_p(kind)}</p><button type="button" class="btn btn--secondary">Baca ulang</button></div></div>',
        )
        + sec(
            4,
            "Hubungkan HP",
            "is-done" if linked else "is-next",
            f'<div class="pf-row">{frame_hp(linked)}<div><p>{hp_p}</p>{hp_btn}</div></div>',
        )
        + "</form>"
    )
    bar_ = f'<div class="pf-bar">{foot}<button type="submit" class="btn btn--primary"{dis}>Daftar</button></div>'
    return pushed(title, body, bar_)


# ---------------------------------------------------------------- Hubungkan HP close-up
FIRST = MHS[0].split()[0]
# Admin voice: the steps describe what the student does on their own phone, read by the admin.
STEPS_STU = (
    f'<ol class="nb-steps"><li>{FIRST} membuka kamera HP-nya dan memindai QR ini.</li>'
    f"<li>{FIRST} mengetuk tautan, lalu membuat passkey dengan sidik jari, wajah, atau PIN HP-nya.</li>"
    f"<li>HP {FIRST} menampilkan HP terhubung. Layar ini berubah sendiri.</li></ol>"
)
WAIT = f'<span class="wait nb-live" role="status">{NOW}Menunggu HP {FIRST}</span>'


def tq_stage(linked):
    n = FIRST
    if linked:
        return stage_raw(
            f'<div class="tq-ok">{BIG_OK}</div>',
            f"HP {n} terhubung",
            f"Passkey tersimpan di HP {n}. Mulai sekarang {n} bisa pinjam lewat QR login di station.",
        )
    # No countdown: the QR rotates silently (round 5).
    return stage_raw(
        f'<div class="tq-box">{QR}</div>',
        f"Minta {n} memindai QR ini",
        "Cukup kamera bawaan HP, tanpa aplikasi. HP harus memakai kunci layar.",
    )


def stage_raw(top, title, sub, extra=""):
    return f'<div class="nb-stage tq-stage">{top}<p class="nb-stage__title">{title}</p><p class="nb-stage__sub">{sub}</p>{extra}</div>'


def st_tautkan(linked):
    n, nim, _, ini = MHS
    tag = "HP terhubung" if linked else "Menunggu HP"
    if linked:
        side = (
            who2(n, nim, ini, tag, True) + '<section class="nb-sec"><dl class="nb-dl">'
            "<dt>HP</dt><dd>Android · Chrome</dd><dt>Terhubung</dt><dd>18 Des, 10.41</dd>"
            "<dt>HP sebelumnya</dt><dd>Tidak ada</dd></dl></section>"
            '<div class="st-tq__foot"><p>Kembali ke formulir dalam 3 detik.</p><button type="button" class="btn btn--primary">Selesai</button></div>'
        )
    else:
        side = (
            who2(n, nim, ini, tag)
            + f'<section class="nb-sec"><h2>Langkah di HP {FIRST}</h2>{STEPS_STU}</section>'
            f'<div class="st-tq__foot">{WAIT}<a href="#">Batal</a></div>'
        )
    dlg = (
        '<div class="st-scrim" aria-hidden="true"></div><div class="st-dlg" role="dialog" aria-labelledby="tq-t">'
        '<div class="st-dlg__head"><h2 id="tq-t">Hubungkan HP</h2><button type="button" class="dialog__close" aria-label="Tutup">×</button></div>'
        f'<div class="st-tq">{tq_stage(linked)}<div class="st-tq__side">{side}</div></div></div>'
    )
    return st_form("mhs", False, dlg)


def hp_tautkan(linked):
    n, nim, _, ini = MHS
    if linked:
        body = (
            tq_stage(True) + '<section class="nb-sec"><dl class="nb-dl">'
            f"<dt>Mahasiswa</dt><dd>{n}<small>{nim}</small></dd><dt>HP</dt><dd>Android · Chrome</dd><dt>Terhubung</dt><dd>18 Des, 10.41</dd></dl></section>"
        )
        return pushed(
            "Hubungkan HP",
            body,
            bar("Kembali ke formulir", None, icon=""),
            left="",
            sub=n,
        )  # noqa: F821
    body = (
        tq_stage(False)
        + f'<section class="nb-sec"><h2>Langkah di HP {FIRST}</h2>{STEPS_STU}</section>'
    )
    return pushed(
        "Hubungkan HP",
        body,
        f'<div class="nb-actions nb-actions--status">{WAIT}</div>',
        sub=n,
    )


def stu_linked():
    n, nim, _, _ = MHS
    return (
        f'<div class="stu"><img class="orbit-s" src="/static/assets/orbit.svg" alt="Orbit" width="81" height="24">'
        f'<div class="stu__body"><span class="stu__ok nb-pop"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="#fff" stroke-width="2.6"/></svg></span>'
        f'<h1>HP terhubung</h1><div class="who"><strong>{n}</strong><span>{nim}</span></div>'
        "<p>Passkey Orbit tersimpan di HP ini. Untuk pinjam: pindai QR di layar station, ketuk tautannya, lalu masuk dengan sidik jari, wajah, atau PIN HP.</p>"
        '<p class="muted">Halaman ini boleh ditutup.</p></div></div>'
    )


# ---------------------------------------------------------------- Peminjam
PEOPLE = [  # name, nim, hp, card, loan (item, phone date, station date, late)
    ("Budi Santoso", "13321045", True, True, None),
    (
        "Siti Rahmawati",
        "13322007",
        True,
        True,
        ("Multimeter #2", "18 Des", "Batas 18 Des, 16.00", False),
    ),
    ("Dimas Pratama", "13323110", True, False, None),
    (
        "Ahmad Fauzi",
        "13321102",
        True,
        True,
        ("Solder #1", "Terlambat", "Terlambat sejak 16 Des", True),
    ),
    ("Nadia Putri", "13322045", False, True, None),
    ("Rizky Hidayat", "13323017", True, True, None),
]
CHIPS = ("Semua", "Meminjam", "Terlambat", "Belum lengkap")
META = "6 mahasiswa · 2 belum lengkap"


def chips(cls="chip"):
    return "".join(
        f'<button type="button" class="{cls}"{" aria-pressed=" + chr(34) + "true" + chr(34) if c == "Semua" else ""}>{c}</button>'
        for c in CHIPS
    )


def marks(hp, card):
    h = f'<i class="{"" if hp else "warn"}" title="{"HP terhubung" if hp else "HP belum terhubung"}">{PHONE_OK if hp else PHONE}</i>'
    c = f'<i class="{"" if card else "warn"}" title="{"Kartu terdaftar" if card else "Kartu belum ada"}">{CARD_S}</i>'
    return f'<span class="mk" role="img" aria-label="{"HP terhubung" if hp else "HP belum terhubung"}, {"kartu terdaftar" if card else "kartu belum ada"}">{h}{c}</span>'


def missing(hp, card):
    m = [t for ok, t in ((hp, "HP"), (card, "kartu")) if not ok]
    return (m[0][0].upper() + " dan ".join(m)[1:] + " belum ada") if m else ""


def hp_rows(hl=None, uncard=None):
    out = ""
    for n, nim, hp, card, loan in PEOPLE:
        if n == uncard:
            card = False
        if loan:
            l2 = f'<span class="{"late" if loan[3] else ""}">{loan[0]} · {loan[1]}</span>'
        elif missing(hp, card):
            l2 = f'<span class="warn">{missing(hp, card)}</span>'
        else:
            l2 = "<span>Lengkap</span>"
        cls = ' class="is-hl"' if n == hl else ""
        out += f'<li{cls}><div><strong>{n}<small>{nim}</small></strong><div class="l2">{l2}</div></div>{marks(hp, card)}{CHEV}</li>'  # noqa: F821
    return out


def hp_peminjam(hl=None, overlay="", toast="", uncard=None):
    action = '<a class="ptop__action" href="#" aria-label="Daftar mahasiswa">Daftar</a>'
    meta = "6 mahasiswa · 3 belum lengkap" if uncard else META
    return (
        f'<div class="app">{ptop("Peminjam", action=action)}{tabbar("Peminjam")}<main class="app-main"><div class="page page--admin">'  # noqa: F821
        '<div class="atabs m-tabs" role="tablist" aria-label="Jenis peminjam"><a href="#" role="tab" aria-selected="true">Mahasiswa</a><a href="#" role="tab" aria-selected="false">Non-mahasiswa</a></div>'
        f'<div class="nb-headrow"><span>{meta}</span><button type="button" class="nb-textbtn" aria-haspopup="dialog">{LIST_ICON}Daftar NIM</button></div>'  # noqa: F821
        '<div class="nb-search"><label class="visually-hidden" for="s">Cari</label><input class="input input--sm" id="s" type="search" placeholder="Nama, NIM, atau email"></div>'
        f'<div class="nb-chips"><div class="nb-chips__row" role="group" aria-label="Tampilkan">{chips()}</div></div>'
        f'<ul class="nb-list r2-list">{hp_rows(hl, uncard)}</ul>{credit()}'  # noqa: F821
        f"</div></main>{toast}{overlay}</div>"
    )


def st_peminjam(overlay="", hl=None):
    rows = ""
    for n, nim, hp, card, loan in PEOPLE:
        hpc = (
            f'<span class="tbl-hp">{PHONE_OK}Terhubung</span>'
            if hp
            else f'<span class="tbl-hp status--warn">{PHONE}Belum terhubung</span>'
        )
        cc = (
            f'<span class="tbl-hp">{CARD_S}Terdaftar</span>'
            if card
            else f'<span class="tbl-hp status--warn">{CARD_S}Belum ada</span>'
        )
        if loan:
            due = f'<span class="sub{" status--warn" if loan[3] else ""}">{loan[2]}</span>'
            ln = f"<div><strong>{loan[0]}</strong>{due}</div>"
        else:
            ln = '<span class="muted">Tidak ada pinjaman</span>'
        st = ' style="background:#fbf7ea"' if n == hl else ""
        rows += (
            f'<tr{st}><td><strong>{n}</strong><span class="sub num">{nim}</span></td><td>{hpc}</td><td>{cc}</td><td>{ln}</td>'
            '<td class="actions"><button type="button" class="btn btn--secondary btn--sm rowmenu__button">Kelola</button></td></tr>'
        )
    body = (
        '<div class="page-head"><div><h1>Peminjam</h1></div>'
        '<div class="page-head__actions"><button type="button" class="btn btn--secondary">Daftar NIM</button><a class="btn btn--primary" href="#">+ Daftar mahasiswa</a></div></div>'
        '<div class="atabs" role="tablist" aria-label="Jenis peminjam"><a href="#" role="tab" aria-selected="true">Mahasiswa</a><a href="#" role="tab" aria-selected="false">Non-mahasiswa</a></div>'
        '<div class="st-tools"><label class="visually-hidden" for="ss">Cari</label><input class="input input--sm" id="ss" type="search" placeholder="Cari nama, NIM, atau email">'
        f'<div class="st-chips" role="group" aria-label="Tampilkan">{chips()}</div></div>'
        f'<div class="st-sec-head"><span>{META}</span></div>'
        '<table class="table"><thead><tr><th scope="col">Mahasiswa</th><th scope="col">HP</th><th scope="col">Kartu</th><th scope="col">Pinjaman aktif</th><th scope="col"><span class="visually-hidden">Tindakan</span></th></tr></thead>'
        f"<tbody>{rows}</tbody></table>{credit()}"  # noqa: F821
    )
    return st_page(body, "Peminjam", overlay)


# ---------------------------------------------------------------- Kelola
def kelola_menu():
    return (
        '<ul class="nb-menu">'
        '<li class="row2"><div><b>Hubungkan ulang HP</b><span>Budi membuat passkey baru di HP barunya. Passkey lama dicabut.</span></div><span class="st">Terhubung</span></li>'
        "<li><b>Lepas HP</b><span>Passkey dicabut. Budi tidak bisa pinjam lewat HP sampai dihubungkan lagi</span></li>"
        '<li class="row2"><div><b>Lepas kartu</b><span>Kartu •• •• 3F 9A bisa didaftarkan lagi ke siapa saja</span></div><span class="st">Terdaftar</span></li>'
        "<li><b>Reset sidik chip</b><span>Station menyimpan ulang chip pada tempelan berikutnya</span></li>"
        '<li class="sep danger"><b>Hapus mahasiswa</b><span>Riwayat peminjaman tetap tersimpan</span></li></ul>'
    )


def kelola_head():
    return (
        '<div class="nb-sheet__head nb-who-head"><span class="nb-ava" aria-hidden="true">BS</span><div><strong>Budi Santoso</strong><span>13321045</span>'
        "<span>HP terhubung 12 Des · Kartu •• •• 3F 9A</span></div></div>"
    )


def hp_kelola():
    sheet = (
        '<div class="nb-scrim" aria-hidden="true"></div><div class="nb-sheet" role="dialog" aria-label="Kelola Budi Santoso"><div class="sheet__grab" aria-hidden="true"></div>'
        f"{kelola_head()}{kelola_menu()}</div>"
    )
    return hp_peminjam(hl="Budi Santoso", overlay=sheet)


def st_kelola():
    dlg = (
        '<div class="st-scrim" aria-hidden="true"></div><div class="st-dlg st-kel" role="dialog" aria-labelledby="kl-t">'
        '<div class="st-dlg__head"><h2 id="kl-t">Kelola</h2><button type="button" class="dialog__close" aria-label="Tutup">×</button></div>'
        f"{kelola_head()}{kelola_menu()}</div>"
    )
    return st_peminjam(dlg, hl="Budi Santoso")


# ---------------------------------------------------------------- NFC boards (R2 copies of the nfc group's boards)
def hp_kartu_mulai():
    body = (
        stage(  # noqa: F821
            "start",
            "Baca kartu Budi dengan HP ini",
            "Minta kartunya, lalu tempelkan di belakang HP ini. Budi tidak perlu ke station.",
        )
        + who2("Budi Santoso", "13321045", "BS", "Belum ada kartu")
        + '<section class="nb-sec"><h2>Kartu</h2><p class="nb-hint" style="margin:0;font-size:14px;color:var(--c-ink)">'
        "Setiap peminjam wajib punya kartu terdaftar. Dengan kartu, Budi cukup menempelkannya di station untuk pinjam, tanpa membuka HP.</p></section>"
    )
    return pushed(
        "Daftarkan kartu",
        body,
        bar("Baca dengan HP ini", "Baca di station saja"),
        sub="Budi Santoso",
    )  # noqa: F821


def hp_kartu_berhasil():
    body = (
        stage(  # noqa: F821
            "done",
            "Kartu terdaftar",
            "Budi Santoso sekarang bisa membuka sesi pinjam di station dengan kartu ini.",
        )
        + '<section class="nb-sec"><dl class="nb-dl">'
        "<dt>Pemilik</dt><dd>Budi Santoso<small>13321045</small></dd>"
        "<dt>Nomor kartu</dt><dd>•• •• 3F 9A</dd>"
        '<dt>Sidik chip</dt><dd class="nb-pending">Menunggu<small>Disimpan saat kartu pertama kali ditempel di station</small></dd>'
        "<dt>Dibaca dengan</dt><dd>HP ini<small>18 Des, 10.42</small></dd>"
        "</dl></section>"
    )
    return pushed("Kartu terdaftar", body, bar("Selesai", None, icon=""), left="")  # noqa: F821


def nfc_copy(fn, sub="Budi Santoso"):
    """Re-render an nfc board with the round-4 title bar and motion; KTM-only copy made neutral."""
    h = (
        ns[fn]()
        .replace("Tempelkan KTM rata", "Tempelkan kartu rata")
        .replace("Tempelkan kartu ke belakang HP", "Tempelkan kartu Budi di belakang HP ini")
        .replace("Lepas casing HP yang tebal", "Lepas casing HP ini kalau tebal")
    )
    if sub:
        h = h.replace(
            "<b>Daftarkan kartu</b>",
            f'<b>Daftarkan kartu</b><small class="ptop__sub">{sub}</small>',
            1,
        )
    return h


def nfc_test(ok):
    h = ns["nfctest"](ok)
    return h.replace(
        '<span class="ptop__left"></span>',
        f'<span class="ptop__left"><a class="topbar__back" href="#">{BACK}</a></span>',
        1,
    )


def hp_lepas():
    return hp_peminjam(
        hl="Budi Santoso",
        overlay=ns["lepas_sheet"]().replace(
            "Riwayat peminjaman Budi tetap tersimpan.",
            "Budi ditandai Belum lengkap sampai kartu baru didaftarkan. Riwayat peminjaman tetap tersimpan.",
        ),
    )


def hp_lepas_done():
    toast = '<div class="nb-toast" role="status"><span>Kartu Budi Santoso dilepas.</span><a href="#">Daftarkan kartu</a></div>'
    return hp_peminjam(hl="Budi Santoso", toast=toast, uncard="Budi Santoso")


# ----------------------------------------------------------------------------------------------
BOARDS = [  # name, w, h (None = measure), title, fn
    (
        "R2StDaftarMhs",
        1360,
        768,
        "Station · Daftar mahasiswa, lengkap",
        lambda: st_form("mhs", True),
    ),
    (
        "R2StDaftarNM",
        1360,
        768,
        "Station · Daftar non-mahasiswa, menunggu HP",
        lambda: st_form("nm", False),
    ),
    (
        "R2StTautkanHP",
        1360,
        768,
        "Station · Hubungkan HP, QR menunggu",
        lambda: st_tautkan(False),
    ),
    (
        "R2StTautkanHPOk",
        1360,
        768,
        "Station · Hubungkan HP, terhubung",
        lambda: st_tautkan(True),
    ),
    ("R2StPeminjam", 1360, 768, "Station · Peminjam, kolom HP dan Kartu", st_peminjam),
    ("R2StKelola", 1360, 768, "Station · Kelola", st_kelola),
    (
        "R2HPDaftarMhs",
        390,
        844,
        "HP · Daftar mahasiswa, lengkap (tombol Daftar mengambang)",
        lambda: hp_form("mhs", True, 240),
    ),
    (
        "R2HPDaftarNM",
        390,
        844,
        "HP · Daftar non-mahasiswa, menunggu HP (digulir)",
        lambda: hp_form("nm", False, 440),
    ),
    (
        "R2HPTautkanHP",
        390,
        844,
        "HP admin · Hubungkan HP, QR menunggu",
        lambda: hp_tautkan(False),
    ),
    (
        "R2HPTautkanHPOk",
        390,
        844,
        "HP admin · Hubungkan HP, terhubung",
        lambda: hp_tautkan(True),
    ),
    (
        "R2HPMhsTertaut",
        390,
        844,
        "HP mahasiswa · setelah pindai: HP terhubung",
        stu_linked,
    ),
    ("R2HPPeminjam", 390, None, "HP · Peminjam, tanda HP dan Kartu", hp_peminjam),
    ("R2HPKelola", 390, None, "HP · Kelola (bottom sheet)", hp_kelola),
    ("R2HPKartuMulai", 390, 844, "HP · Daftarkan kartu, mulai", hp_kartu_mulai),
    (
        "R2HPKartuSiap",
        390,
        844,
        "HP · Siap baca, tempel kartu",
        lambda: nfc_copy("hp_ready"),
    ),
    (
        "R2HPKartuBaca",
        390,
        844,
        "HP · Membaca kartu (cincin progres)",
        lambda: nfc_copy("hp_reading"),
    ),
    ("R2HPKartuBerhasil", 390, 844, "HP · Kartu terdaftar", hp_kartu_berhasil),
    (
        "R2HPKartuDipakai",
        390,
        844,
        "HP · Gagal: kartu sudah dipakai",
        lambda: nfc_copy("hp_used"),
    ),
    (
        "R2HPKartuNfcMati",
        390,
        844,
        "HP · Gagal: NFC mati atau tidak ada",
        lambda: nfc_copy("hp_off"),
    ),
    (
        "R2HPKartuHabis",
        390,
        844,
        "HP · Gagal: waktu baca habis",
        lambda: nfc_copy("hp_timeout"),
    ),
    ("R2HPKartuLepas", 390, None, "HP · Lepas kartu, konfirmasi", hp_lepas),
    (
        "R2HPKartuLepasSelesai",
        390,
        None,
        "HP · Kartu dilepas, jadi belum lengkap",
        hp_lepas_done,
    ),
    ("R2HPTesNfc", 390, 844, "HP · Tes NFC HP, sedang membaca", lambda: nfc_test(True)),
    (
        "R2HPTesNfcTidak",
        390,
        844,
        "HP · Tes NFC HP, browser tidak mendukung",
        lambda: nfc_test(False),
    ),
]
BLOBS.update(json.load(open(os.path.join(S, "blobs.json"))))


def measure(path, w):
    out = subprocess.run(
        [
            "google-chrome",
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--window-size={w},844",
            "--virtual-time-budget=3000",
            "--dump-dom",
            "file://" + path,
        ],
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    m = re.search(r'data-h="(\d+)"', out)
    return max(844, int(m.group(1))) if m else 844


def main():
    for d in ("site", "root/project", "shots"):
        os.makedirs(os.path.join(S, d), exist_ok=True)
    open(os.path.join(S, "site/a.css"), "w").write(css(True))  # noqa: F821
    bundle = css(False)  # noqa: F821
    nfc_bundle = open(os.path.join(S, "..", "nfc", "nfc-bundle.css")).read()
    blob = (
        BLOBS["nfc-bundle.css"] if bundle == nfc_bundle else BLOBS.get("r2-bundle.css")
    )
    if bundle != nfc_bundle:
        open(os.path.join(S, "r2-bundle.css"), "w").write(bundle)
    style = NFC_EXTRA + R2
    heights = {}
    # Preview only: site/<Board>.html#t130 scales every text size by 1.3, like Android font scaling / WebView textZoom.
    t130 = (
        "<script>if(location.hash=='#t130')addEventListener('DOMContentLoaded',()=>{"
        "const e=[...document.querySelectorAll('body *')].filter(x=>!x.closest('svg'));"
        "const v=e.map(x=>{const c=getComputedStyle(x);return[parseFloat(c.fontSize),c.lineHeight]});"
        "e.forEach((x,i)=>{x.style.fontSize=v[i][0]*1.3+'px';if(v[i][1].endsWith('px'))x.style.lineHeight=parseFloat(v[i][1])*1.3+'px'})})</script>"
    )
    probe = "<script>addEventListener('load',()=>document.documentElement.setAttribute('data-h',document.querySelector('.board-hp').scrollHeight))</script>"
    for name, w, h, title, fn in BOARDS:
        body = fn().replace("HP-nya", "HP-\u2060nya")  # word joiner: never break the line after "HP-"
        if w < 600:
            wrap = (
                f'<div class="board-hp{" auto" if h is None else ""}"'
                + ("" if h is None else f' style="height:{h}px"')
                + ">"
            )
        elif w == 1360:
            wrap = '<div class="board-st">'
        else:
            wrap = f'<div style="width:{w}px">'
        path = os.path.join(S, "site", name + ".html")
        open(path, "w").write(
            '<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Orbit</title>'
            f'<link rel="stylesheet" href="a.css"><style>body{{margin:0}}{style}</style></head><body>{wrap}{assets(body, True)}</div>'  # noqa: F821
            f"{probe if h is None else ''}{t130 if w < 600 else ''}</body></html>"
        )
        if h is None:
            h = measure(path, w)
        heights[name] = h
        if not blob:
            continue
        open(os.path.join(S, "root/project", name + ".dc.html"), "w").write(
            f'<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>{cp(title)}</title>\n<script src="./support.js"></script>\n'
            f'<link rel="stylesheet" href="{blob}">\n</head>\n<body>\n<x-dc>\n<helmet>\n<style>\nbody{{margin:0}}\na{{color:#0a464e}}a:hover{{color:#062f34}}\n{style}\n</style>\n</helmet>\n'
            f"{wrap.replace(' auto', '').replace('>', f' style=height:{h}px>', 1) if w < 600 and 'style' not in wrap else wrap}\n{assets(body, False)}\n</div>\n</x-dc>\n"  # noqa: F821
            f'<script type="text/x-dc" data-dc-script data-props=\'{{"$preview":{{"width":{w},"height":{h}}}}}\'>\nclass Component extends DCLogic {{\n  renderVals() {{\n    return {{}};\n  }}\n}}\n</script>\n</body>\n</html>\n'
        )
    json.dump(heights, open(os.path.join(S, "heights.json"), "w"), indent=1)


ns["BLOBS"] = BLOBS
main()
