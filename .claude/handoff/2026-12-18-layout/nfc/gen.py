"""NFC di HP mockups: bind/unbind a card from the phone, Tes NFC HP and Peminjam phone fixes.

Writes site/<Board>.html (local preview, local fonts) and root/project/<Board>.dc.html (canvas artboard).
Real CSS bundle (tokens, ui, pages, phone-native) + EXTRA below. Shell markup copied from the
running dev app (port 5103, X-Forwarded-For 10.0.0.9), see ref/.
usage: python3 gen.py   (blobs.json next to this file maps asset name -> /_blob/ path)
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
BLOBS = {
    "orbit-light.svg": "/_blob/c6e4bc050166c4f04f671e2320eabdaa",
    "Logo_Institut_Teknologi_Bandung.png": "/_blob/8648c13751e788c066c3233e0191578b",
    "Logo_Teknik_Fisika_wide.jpg": "/_blob/f8f5d313942551a2b8436d0b24d3862c",
}
bp = os.path.join(S, "blobs.json")
if os.path.exists(bp):
    BLOBS.update(json.load(open(bp)))

EXTRA = r"""
:root{--nb-ease:cubic-bezier(0.2,0.8,0.2,1)}
.board-hp{position:relative;width:100%;max-width:390px;min-height:844px;overflow:hidden;background:#fff}
.board-hp .app{min-height:844px}
/* ---- stage: the teal title bar continues into a dark stage that holds the illustration ---- */
.nb-stage{position:relative;margin:0 -16px;padding:8px 16px 20px;background:var(--c-dark);color:var(--c-on-dark-soft);text-align:center}
.nb-stage svg.nb-ill{display:block;width:100%;max-width:300px;height:auto;margin:0 auto}
.nb-stage__title{margin:4px 0 0;color:#fff;font-size:22px;font-weight:700;line-height:1.25;letter-spacing:-0.01em;text-wrap:balance}
.nb-stage__sub{margin:6px auto 0;max-width:30ch;color:var(--c-on-dark-muted);font-size:14px;line-height:1.45;text-wrap:pretty}
.nb-stage--warn .nb-stage__title{color:#fff}
/* countdown: tabular numbers and a gold hairline that drains */
.nb-count{display:flex;align-items:baseline;justify-content:center;gap:8px;margin-top:14px;font-variant-numeric:tabular-nums}
.nb-count b{color:var(--c-accent);font-size:28px;font-weight:600;line-height:1}
.nb-count span{color:var(--c-on-dark-subtle);font-size:13px}
.nb-bar{height:2px;margin:10px auto 0;max-width:240px;background:var(--c-dark-4)}
.nb-bar i{display:block;height:100%;background:var(--c-accent)}
.nb-bar--zero i{width:0}
/* person strip */
.nb-who{display:grid;grid-template-columns:44px minmax(0,1fr) auto;align-items:center;gap:12px;padding:14px 0;border-bottom:1px solid var(--c-hairline)}
.nb-who .nb-ava{display:grid;place-items:center;width:44px;height:44px;background:var(--c-fill);color:var(--c-ink);font-weight:700;font-size:15px}
.nb-who strong{display:block;font-size:16px;line-height:1.3;color:var(--c-ink)}
.nb-who span{display:block;font-size:13px;line-height:1.35;color:var(--c-text-muted);font-variant-numeric:tabular-nums}
.nb-who em{font-style:normal;font-size:12px;font-weight:600;color:var(--c-warn);white-space:nowrap}
.nb-who em.ok{color:var(--c-brand)}
/* sections */
.nb-sec{padding:16px 0 4px}
.nb-sec h2{margin:0 0 10px;font-size:13px;font-weight:600;letter-spacing:.02em;color:var(--c-text-muted)}
.nb-seg{display:flex}
.nb-seg button{flex:1 1 0;min-height:44px;margin-left:-1px;padding:0 8px;border:1px solid var(--c-hairline);background:#fff;color:var(--c-ink);font:600 15px/1.2 var(--font-sans)}
.nb-seg button:first-child{margin-left:0}
.nb-seg button[aria-checked="true"]{position:relative;background:var(--c-ink);border-color:var(--c-ink);color:#fff}
.nb-hint{margin:8px 0 0;font-size:13px;line-height:1.45;color:var(--c-text-muted)}
.nb-steps{margin:0;padding:0;list-style:none;counter-reset:s}
.nb-steps li{display:grid;grid-template-columns:24px minmax(0,1fr);gap:12px;align-items:start;padding:10px 0;font-size:15px;line-height:1.45;color:var(--c-ink)}
.nb-steps li+li{border-top:1px solid var(--c-hairline)}
.nb-steps li::before{counter-increment:s;content:counter(s);display:grid;place-items:center;width:24px;height:24px;background:var(--c-ink);color:#fff;font-size:13px;font-weight:700}
.nb-check{margin:0;padding:0;list-style:none}
.nb-check li{display:flex;align-items:center;gap:12px;min-height:44px;font-size:15px;color:var(--c-text-muted)}
.nb-check li+li{border-top:1px solid var(--c-hairline)}
.nb-check li.done{color:var(--c-ink)}
.nb-check li.now{color:var(--c-ink);font-weight:600}
.nb-check svg{flex:none;width:20px;height:20px}
.nb-dl{margin:0;display:grid;grid-template-columns:auto minmax(0,1fr)}
.nb-dl dd{padding-left:16px!important}
.nb-dl dt,.nb-dl dd{margin:0;padding:12px 0;border-top:1px solid var(--c-hairline);font-size:15px;line-height:1.4}
.nb-dl dt:first-of-type,.nb-dl dt:first-of-type+dd{border-top:0}
.nb-dl dt{color:var(--c-text-muted)}
.nb-dl dd{color:var(--c-ink);font-weight:600;text-align:right;font-variant-numeric:tabular-nums}
.nb-dl dd small{display:block;font-size:12px;font-weight:400;color:var(--c-text-muted)}
.nb-pending{color:var(--c-warn)!important}
/* sticky action bar of a pushed screen */
.nb-actions{position:absolute;left:0;right:0;bottom:0;z-index:5;display:flex;flex-direction:column;gap:4px;padding:12px 16px 20px;background:#fff;border-top:1px solid var(--c-hairline)}
.nb-actions .btn{width:100%;min-height:52px;font-size:17px}
.nb-actions .nb-link{display:flex;align-items:center;justify-content:center;min-height:44px;color:var(--c-brand);font-size:15px;font-weight:600}
.nb-actions .btn svg{width:20px;height:20px;margin-right:10px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.nb-note{display:flex;gap:10px;margin:14px 0 0;padding:12px 14px;border:1px solid var(--c-hairline);background:#fffdf7;font-size:14px;line-height:1.45;color:var(--c-ink)}
.nb-note svg{flex:none;width:18px;height:18px;margin-top:1px;fill:none;stroke:var(--c-warn);stroke-width:1.8}
.nb-err{display:inline-flex;align-items:center;gap:6px;margin-top:10px;padding:4px 10px;border:1px solid #e9a29b;color:#ffd9d4;font-size:12px;font-weight:600;letter-spacing:.02em}
/* ---- motion: one authored moment (card meets phone, field ripples). Off for reduced motion. ---- */
@media (prefers-reduced-motion:no-preference){
 .nb-ill .card-move{animation:nb-tap 2.4s var(--nb-ease) infinite}
 .nb-ill .ripple{transform-box:fill-box;transform-origin:center;animation:nb-ripple 2.4s var(--nb-ease) infinite}
 .nb-ill .ripple.r2{animation-delay:.3s}.nb-ill .ripple.r3{animation-delay:.6s}
 .nb-ill .spin{transform-box:fill-box;transform-origin:center;animation:nb-spin 1.1s linear infinite}
}
@keyframes nb-tap{0%,100%{transform:translate(0,0)}45%,70%{transform:translate(-26px,-30px)}}
@keyframes nb-ripple{0%{opacity:0;transform:scale(.7)}35%{opacity:.9}100%{opacity:0;transform:scale(1.25)}}
@keyframes nb-spin{to{transform:rotate(360deg)}}
/* ---- bottom sheets drawn open (static) ---- */
.nb-scrim{position:absolute;inset:0;z-index:40;background:rgb(10 70 78 / .45)}
.nb-sheet{position:absolute;left:0;right:0;bottom:0;z-index:41;padding:0 16px 20px;background:#fff;border-top:1px solid var(--c-ink)}
.nb-sheet .sheet__grab{width:36px;height:4px;margin:8px auto 10px;background:var(--c-hairline)}
.nb-sheet h2{margin:0;font-size:19px;font-weight:700;line-height:1.3;color:var(--c-ink);text-wrap:balance}
.nb-sheet p{margin:8px 0 0;font-size:15px;line-height:1.5;color:var(--c-ink)}
.nb-sheet .btn{width:100%;min-height:52px;font-size:17px}
.nb-sheet__btns{display:flex;flex-direction:column;gap:8px;margin-top:18px}
.nb-sheet__head{display:grid;grid-template-columns:72px minmax(0,1fr);gap:14px;align-items:center;padding-bottom:14px;border-bottom:1px solid var(--c-hairline)}
.nb-sheet__head strong{display:block;font-size:17px;color:var(--c-ink)}
.nb-sheet__head span{display:block;font-size:13px;color:var(--c-text-muted);font-variant-numeric:tabular-nums}
.nb-menu{margin:0 -16px;padding:0;list-style:none}
.nb-menu li{display:flex;flex-direction:column;justify-content:center;min-height:60px;padding:8px 16px;border-bottom:1px solid var(--c-hairline)}
.nb-menu li b{font-size:17px;font-weight:600;color:var(--c-ink)}
.nb-menu li span{font-size:13px;color:var(--c-text-muted)}
.nb-menu li.danger b{color:var(--c-danger)}
.nb-menu li.sep{border-top:8px solid var(--c-fill)}
.nb-menu li.new b::after{content:"baru";margin-left:10px;padding:1px 6px;background:var(--c-accent);color:var(--c-ink);font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;vertical-align:2px}
/* ---- Peminjam phone list ---- */
.nb-headrow{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:2px 0 10px}
.nb-headrow span{font-size:13px;color:var(--c-text-muted);font-variant-numeric:tabular-nums}
.nb-textbtn{display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0;border:0;background:none;color:var(--c-brand);font:600 15px/1 var(--font-sans);white-space:nowrap}
.nb-textbtn svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.nb-chips{position:relative;margin:0 -16px 4px}
.nb-chips__row{display:flex;gap:8px;overflow-x:auto;padding:0 16px;scrollbar-width:none}
.nb-chips__row .chip{flex:none;height:40px;padding:0 14px;border:1px solid var(--c-hairline);background:#fff;color:var(--c-ink);font:600 14px/1 var(--font-sans);white-space:nowrap}
.nb-chips__row .chip[aria-pressed="true"]{background:var(--c-ink);border-color:var(--c-ink);color:#fff}
.nb-chips__row .chip small{margin-left:6px;font-weight:400;font-size:12px;opacity:.75}
.nb-chips::after{content:"";position:absolute;top:0;right:0;bottom:0;width:48px;background:linear-gradient(90deg,rgb(255 255 255 / 0),#fff 90%);pointer-events:none}
.nb-search{margin:0 0 12px}
.nb-search .input{width:100%;min-height:44px}
.nb-list{margin:0 -16px;padding:0;list-style:none;border-top:1px solid var(--c-hairline)}
.nb-list li{display:grid;grid-template-columns:minmax(0,1fr) 20px;align-items:center;gap:12px;min-height:64px;padding:10px 16px;border-bottom:1px solid var(--c-hairline)}
.nb-list strong{font-size:16px;font-weight:600;line-height:1.3;color:var(--c-ink)}
.nb-list strong small{margin-left:8px;font-size:13px;font-weight:400;color:var(--c-text-muted);font-variant-numeric:tabular-nums}
.nb-list .l2{display:flex;align-items:center;gap:6px;margin-top:2px;font-size:13px;color:var(--c-text-muted)}
.nb-list .l2 svg{flex:none;width:16px;height:12px}
.nb-list .l2 .warn{color:var(--c-warn);font-weight:600}
.nb-list .l2 .late{color:var(--c-danger);font-weight:600}
.nb-list .chev{width:20px;height:20px;fill:none;stroke:var(--c-text-subtle);stroke-width:1.8}
.nb-list li.is-hl{background:#fbf7ea}
.nb-toast{position:absolute;left:16px;right:16px;bottom:72px;z-index:30;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 14px;background:var(--c-ink);color:#fff;font-size:14px;font-weight:600}
.nb-toast a{color:var(--c-accent);white-space:nowrap}
/* ---- credit, new structure ---- */
.nb-credit{display:flex;flex-direction:column;gap:10px;margin-top:28px;padding-bottom:72px;color:var(--c-text-muted);font-size:13px;font-weight:300}
.nb-credit__r1{display:flex;align-items:center;gap:12px}
.nb-credit__r1 i{flex:1;height:1px;background:var(--c-hairline)}
.nb-credit__r2{display:flex;align-items:center;gap:12px}
.nb-credit__r2 img{height:26px;width:auto}
.nb-credit__r2 .v{width:1px;height:26px;background:var(--c-hairline)}
.nb-credit__r2 .n{display:flex;flex-direction:column;line-height:1.25;white-space:nowrap}
/* ---- Tes NFC HP ---- */
.nb-stack{display:flex;flex-direction:column;gap:12px}
.nb-stack .notice{margin:0;font-size:14px;line-height:1.5}
.nb-log{margin:0 -16px;padding:0;list-style:none;border-top:1px solid var(--c-hairline)}
.nb-log li{display:grid;grid-template-columns:64px minmax(0,1fr);gap:12px;padding:12px 16px;border-bottom:1px solid var(--c-hairline);font-size:14px;line-height:1.45;color:var(--c-ink)}
.nb-log time{font-variant-numeric:tabular-nums;color:var(--c-text-muted)}
.nb-log b{display:block;font-weight:600}
.nb-log code{font:inherit;font-variant-numeric:tabular-nums;letter-spacing:.02em}
.nb-tags{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.nb-tags span{padding:1px 8px;border:1px solid var(--c-hairline);font-size:12px;font-weight:600}
.nb-empty{padding:16px 0;font-size:14px;color:var(--c-text-muted)}
.nb-h{display:flex;align-items:baseline;justify-content:space-between;margin:22px 0 10px}
.nb-h h2{margin:0;font-size:17px;font-weight:700;color:var(--c-ink)}
.nb-h span{font-size:13px;color:var(--c-text-muted)}
.nb-runbar{display:flex;gap:8px;margin-top:14px}
.nb-runbar .btn{flex:1;min-height:48px;font-size:16px}
.nb-stage .btn--onDark{background:transparent;border:1px solid var(--c-on-dark-line);color:#fff}
/* ---- PC board ---- */
.nb-pc{display:grid;grid-template-columns:minmax(0,520px) minmax(0,1fr);gap:56px;padding-top:24px;border-top:1px solid var(--c-ink)}
.nb-pc .nb-stage{margin:0;padding:28px 32px 28px}
.nb-pc .nb-stage svg.nb-ill{max-width:420px}
.nb-pc .nb-stage__title{font-size:26px}
.nb-pc .nb-stage__sub{font-size:15px;max-width:36ch}
.nb-pc .nb-count b{font-size:34px}
.nb-pc .nb-bar{max-width:320px}
.nb-pc__side{display:flex;flex-direction:column;gap:4px}
.nb-pc__side .nb-who{padding-top:0}
.nb-pc__side .nb-seg{max-width:420px}
.nb-pc__foot{display:flex;align-items:center;justify-content:space-between;margin-top:32px;padding-top:16px;border-top:1px solid var(--c-hairline)}
.nb-pc__foot p{margin:0;color:var(--c-text-muted)}
.nb-pc__foot .form__actions{display:flex;align-items:center;gap:24px;margin:0}
.nb-pc .nb-who strong{font-size:18px}
.nb-pc .nb-steps li{font-size:16px}
"""

# ----------------------------------------------------------------------------------------------
# Illustrations (authored SVG, theme colours, square-ish geometry)
TEAL, TEAL2, TEAL3, GOLD, CREAM, INK = (
    "#0A464E",
    "#08373D",
    "#2A5F66",
    "#EEB23A",
    "#F2EAD3",
    "#0B2A2E",
)


def card_svg(x, y, rot=-14, cls="card-move", fill=CREAM, faded=False):
    """A KTM-like card: cream body, gold chip, teal photo block and text lines."""
    op = ' opacity="0.45"' if faded else ""
    return (
        f'<g class="{cls}"{op}><g transform="translate({x} {y}) rotate({rot})">'
        f'<rect x="0" y="0" width="150" height="95" rx="6" fill="{fill}" stroke="{GOLD}" stroke-width="1.2"/>'
        f'<rect x="0" y="0" width="150" height="20" rx="6" fill="{TEAL3}"/><rect x="0" y="12" width="150" height="8" fill="{TEAL3}"/>'
        f'<text x="10" y="14" font-family="Poppins,sans-serif" font-size="9" font-weight="700" fill="{CREAM}" letter-spacing=".6">KARTU MAHASISWA</text>'
        f'<rect x="12" y="32" width="26" height="20" rx="3" fill="{GOLD}"/>'
        f'<path d="M12 42h26M25 32v20M19 32v6M31 46v6" stroke="{TEAL2}" stroke-width=".8" opacity=".55"/>'
        f'<rect x="112" y="30" width="28" height="34" fill="{TEAL}" opacity=".85"/>'
        f'<circle cx="126" cy="42" r="6" fill="{CREAM}" opacity=".7"/><path d="M116 62c2-7 6-10 10-10s8 3 10 10" fill="{CREAM}" opacity=".7"/>'
        f'<rect x="12" y="62" width="70" height="5" fill="{INK}" opacity=".7"/><rect x="12" y="72" width="52" height="4" fill="{INK}" opacity=".35"/>'
        f'<rect x="12" y="80" width="60" height="4" fill="{INK}" opacity=".35"/></g></g>'
    )


def phone_back(x=110, y=18, w=112, h=200):
    """Back of a phone: rounded body (a physical object), camera bump, NFC zone marker."""
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="{TEAL2}" stroke="{TEAL3}" stroke-width="1.5"/>'
        f'<rect x="{x + 4}" y="{y + 4}" width="{w - 8}" height="{h - 8}" rx="15" fill="none" stroke="#0E525B" stroke-width="1"/>'
        f'<rect x="{x + 12}" y="{y + 12}" width="34" height="50" rx="9" fill="#06292E" stroke="{TEAL3}"/>'
        f'<circle cx="{x + 29}" cy="{y + 25}" r="7" fill="#0C3B41" stroke="{TEAL3}"/><circle cx="{x + 29}" cy="{y + 47}" r="7" fill="#0C3B41" stroke="{TEAL3}"/>'
        f'<circle cx="{x + 29}" cy="{y + 25}" r="2.5" fill="{TEAL3}"/><circle cx="{x + 29}" cy="{y + 47}" r="2.5" fill="{TEAL3}"/>'
    )


def nfc_zone(cx, cy, active=True):
    c = GOLD if active else TEAL3
    return (
        f'<g fill="none" stroke="{c}" stroke-linecap="round">'
        f'<circle class="ripple r1" cx="{cx}" cy="{cy}" r="16" stroke-width="1.6"/>'
        f'<circle class="ripple r2" cx="{cx}" cy="{cy}" r="28" stroke-width="1.2" opacity=".7"/>'
        f'<circle class="ripple r3" cx="{cx}" cy="{cy}" r="40" stroke-width="1" opacity=".45"/></g>'
        f'<g fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round"><path d="M{cx - 4} {cy - 6}a8 8 0 0 1 0 12M{cx + 1} {cy - 10}a13 13 0 0 1 0 20"/></g>'
    )


def ill(state):
    """state: start | ready | reading | done | used | off | timeout | unbind"""
    w, h = 320, 236
    px, py = 104, 18
    cx, cy = px + 56, py + 104  # NFC antenna: centre of the back
    parts = [
        f'<svg class="nb-ill" viewBox="0 0 {w} {h}" role="img" aria-label="{ALT[state]}" xmlns="http://www.w3.org/2000/svg">'
    ]
    parts.append(
        f'<ellipse cx="{cx}" cy="{py + 206}" rx="90" ry="6" fill="#06292E" opacity=".6"/>'
    )
    if state == "station":  # the station's card reader: a flat pad, not a phone
        parts.append(
            f'<rect x="60" y="70" width="200" height="130" fill="{TEAL2}" stroke="{TEAL3}" stroke-width="1.5"/>'
            f'<rect x="60" y="70" width="200" height="22" fill="#06292E"/>'
            f'<text x="72" y="85" font-family="Poppins,sans-serif" font-size="9" font-weight="600" fill="{TEAL3}" letter-spacing=".8">PEMBACA KARTU</text>'
            f'<circle cx="244" cy="81" r="3" fill="{GOLD}"/>'
        )
        parts.append(nfc_zone(160, 146))
        parts.append(card_svg(156, 114, -8))
        parts.append("</svg>")
        return "".join(parts)
    parts.append(phone_back(px, py))
    if state == "start":
        parts.append(
            f'<g fill="none" stroke="{TEAL3}" stroke-dasharray="3 5" stroke-width="1.4"><circle cx="{cx}" cy="{cy}" r="30"/></g>'
        )
        parts.append(
            f'<path d="M{cx - 4} {cy - 6}a8 8 0 0 1 0 12M{cx + 1} {cy - 10}a13 13 0 0 1 0 20" fill="none" stroke="{GOLD}" stroke-width="1.8" stroke-linecap="round"/>'
        )
        parts.append(card_svg(150, 118, -10, cls="card-still"))
    elif state == "ready":
        parts.append(nfc_zone(cx, cy))
        parts.append(
            f'<path d="M200 184 l-22 -22" stroke="{GOLD}" stroke-width="1.4" stroke-dasharray="2 5" stroke-linecap="round" opacity=".8"/>'
        )
        parts.append(card_svg(150, 124, -10))
    elif state == "reading":
        parts.append(card_svg(98, 70, -6, cls="card-still"))
        parts.append(
            f'<g fill="none" stroke="{GOLD}" stroke-linecap="round"><circle cx="{cx}" cy="{cy}" r="58" stroke-width="1" opacity=".35"/>'
            f'<path class="spin" d="M{cx} {cy - 58}a58 58 0 0 1 58 58" stroke-width="2.4"/></g>'
        )
    elif state == "done":
        parts.append(card_svg(98, 70, -6, cls="card-still"))
        parts.append(
            f'<circle cx="{cx + 70}" cy="{py + 24}" r="24" fill="{GOLD}"/>'
            f'<path d="M{cx + 59} {py + 24}l8 8 15-16" fill="none" stroke="{INK}" stroke-width="3" stroke-linecap="square"/>'
        )
    elif state == "used":
        parts.append(card_svg(98, 70, -6, cls="card-still"))
        parts.append(
            f'<circle cx="{cx + 70}" cy="{py + 24}" r="22" fill="#B42318"/>'
            f'<path d="M{cx + 70} {py + 12}v14M{cx + 70} {py + 33}v1" stroke="#fff" stroke-width="3" stroke-linecap="round"/>'
        )
    elif state == "off":
        parts.append(
            f'<g fill="none" stroke="{TEAL3}" stroke-width="1.4"><circle cx="{cx}" cy="{cy}" r="30"/></g>'
            f'<path d="M{cx - 4} {cy - 6}a8 8 0 0 1 0 12M{cx + 1} {cy - 10}a13 13 0 0 1 0 20" fill="none" stroke="{TEAL3}" stroke-width="1.8" stroke-linecap="round"/>'
            f'<path d="M{cx - 24} {cy - 24}l48 48" stroke="#E9A29B" stroke-width="2.2" stroke-linecap="round"/>'
        )
    elif state == "timeout":
        parts.append(
            f'<g fill="none" stroke="{TEAL3}" stroke-width="1.4"><circle cx="{cx}" cy="{cy}" r="30"/></g>'
            f'<g fill="none" stroke="{GOLD}" stroke-width="2" stroke-linecap="round"><circle cx="{cx}" cy="{cy}" r="13"/><path d="M{cx} {cy - 7}v7l5 3"/></g>'
        )
    parts.append("</svg>")
    return "".join(parts)


ALT = {
    "start": "Kartu di samping bagian belakang HP",
    "ready": "Kartu ditempelkan ke bagian belakang HP, dekat kamera",
    "reading": "Kartu menempel di belakang HP, sedang dibaca",
    "done": "Kartu menempel di belakang HP, tanda centang",
    "used": "Kartu dengan tanda peringatan",
    "off": "NFC HP mati",
    "timeout": "Waktu baca habis",
    "unbind": "Kartu dilepas",
    "station": "Kartu ditempelkan ke pembaca kartu di station",
}


def mini_card(dashed=False):
    """Small card glyph for sheets (72x48)."""
    if dashed:
        return (
            '<svg viewBox="0 0 72 48" width="72" height="48" aria-hidden="true"><rect x="1" y="1" width="70" height="46" rx="4" fill="none" '
            f'stroke="{TEAL3}" stroke-dasharray="4 4"/><path d="M24 24h24" stroke="{TEAL3}" stroke-width="2"/></svg>'
        )
    return (
        '<svg viewBox="0 0 72 48" width="72" height="48" aria-hidden="true">'
        f'<rect x=".5" y=".5" width="71" height="47" rx="4" fill="{CREAM}" stroke="{GOLD}"/>'
        f'<rect x=".5" y=".5" width="71" height="10" rx="4" fill="{TEAL3}"/><rect x=".5" y="6" width="71" height="5" fill="{TEAL3}"/>'
        f'<rect x="7" y="17" width="13" height="10" rx="2" fill="{GOLD}"/><rect x="53" y="16" width="12" height="16" fill="{TEAL}"/>'
        f'<rect x="7" y="33" width="34" height="3" fill="{INK}" opacity=".6"/><rect x="7" y="39" width="24" height="3" fill="{INK}" opacity=".3"/></svg>'
    )


CARD_ICON = (
    '<svg viewBox="0 0 16 12" aria-hidden="true"><rect x=".75" y=".75" width="14.5" height="10.5" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.3"/>'
    '<rect x="3" y="4" width="3.5" height="3" fill="currentColor"/></svg>'
)
CHEV = '<svg class="chev" viewBox="0 0 20 20" aria-hidden="true"><path d="M8 5l5 5-5 5"/></svg>'
PHONE_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M10.5 5.5h3"/><path d="M14 11a3 3 0 0 1 0 4M16.2 9.2a6 6 0 0 1 0 7.6"/></svg>'
STATION_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="12"/><path d="M8 20h8M12 16v4"/></svg>'
OK = f'<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="0" y="0" width="20" height="20" fill="{TEAL}"/><path d="M5 10.5l3.2 3L15 6.5" fill="none" stroke="#fff" stroke-width="2"/></svg>'
NOW = f'<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8" fill="none" stroke="{GOLD}" stroke-width="2" stroke-dasharray="30 60"/></svg>'
TODO = '<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="1" y="1" width="18" height="18" fill="none" stroke="#ddd3b8" stroke-width="1.5"/></svg>'
INFO = '<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8"/><path d="M10 9v5M10 6v.5"/></svg>'
LIST_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/></svg>'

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
CUR = ' aria-current="page"'
ORBIT = "/static/assets/orbit-light.svg"
ITB = "/static/assets/Logo_Institut_Teknologi_Bandung.png"
TF = "/static/assets/Logo_Teknik_Fisika_wide.jpg"

WHO = ("Budi Santoso", "13321045", "13321045@mahasiswa.itb.ac.id", "BS")


def tabbar(here):
    tabs = "".join(
        f'<li><a href="#"{CUR if n == here else ""}><svg class="tab__icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="{d}"{x}></path></svg><span>{n}</span></a></li>'
        for n, d, x in ICONS
    )
    return f'<nav class="site-nav" aria-label="Menu admin"><ul>{tabs}</ul></nav>'


def ptop(title, left=None, action=""):
    lft = (
        f'<a class="topbar__back" href="#">{left}</a>'
        if left
        else ""
        if left == ""
        else f'<img class="orbit" src="{ORBIT}" alt="Orbit" width="246" height="73">'
    )
    return (
        f'<header class="topbar topbar--admin ptop"><span class="ptop__left">{lft}</span>'
        f'<span class="ptop__title">{title}</span><span class="ptop__right">{action}</span></header>'
    )


def credit():
    return (
        '<div class="nb-credit"><div class="nb-credit__r1"><span>Developed with</span><i aria-hidden="true"></i></div>'
        f'<div class="nb-credit__r2"><img src="{ITB}" alt="Institut Teknologi Bandung"><span class="v" aria-hidden="true"></span>'
        f'<img src="{TF}" alt="Teknik Fisika ITB"><span class="n"><span>Lab Fabrikasi</span><span>TF ITB</span></span></div></div>'
    )


def pushed(title, body, actions, left="Batal"):
    return (
        f'<div class="app app--pushed">{ptop(title, left)}<main class="app-main"><div class="page page--admin">'
        f"{body}</div></main>{actions}</div>"
    )


def who(tag="Belum ada kartu", ok=False):
    n, nim, mail, ini = WHO
    return (
        f'<div class="nb-who"><span class="nb-ava" aria-hidden="true">{ini}</span>'
        f'<div><strong>{n}</strong><span>{nim}</span></div><em class="{"ok" if ok else ""}">{tag}</em></div>'
    )


def seg(checked="KTM"):
    b = "".join(
        f'<button type="button" role="radio" aria-checked="{str(o == checked).lower()}">{o}</button>'
        for o in ("KTM", "Tidak punya KTM")
    )
    return f'<div class="nb-seg" role="radiogroup" aria-label="Jenis kartu">{b}</div>'


def stage(state, title, sub, extra=""):
    return f'<div class="nb-stage">{ill(state)}<p class="nb-stage__title">{title}</p><p class="nb-stage__sub">{sub}</p>{extra}</div>'


def count(t, pct, note="sisa waktu baca"):
    zero = " nb-bar--zero" if pct == 0 else ""
    return (
        f'<div class="nb-count" role="timer" aria-label="Sisa waktu {t}"><b>{t}</b><span>{note}</span></div>'
        f'<div class="nb-bar{zero}" aria-hidden="true"><i style="width:{pct}%"></i></div>'
    )


def bar(primary, secondary=None, icon=PHONE_ICON, kind="btn--primary"):
    sec = f'<a class="nb-link" href="#">{secondary}</a>' if secondary else ""
    ic = icon or ""
    return f'<div class="nb-actions"><button type="button" class="btn {kind}">{ic}{primary}</button>{sec}</div>'


# ---------------------------------------------------------------- bind flow boards
def hp_start():
    body = (
        stage(
            "start",
            "Baca kartu dengan HP ini",
            "Kartu dibaca langsung oleh HP, tidak perlu ke station. Pilih jenis kartu dulu.",
        )
        + who()
        + '<section class="nb-sec"><h2>Jenis kartu</h2>'
        + seg()
        + '<p class="nb-hint">Tidak punya KTM: kartu NFC lain dipakai dan hanya berlaku untuk NIM ini.</p></section>'
    )
    return pushed(
        "Daftarkan kartu", body, bar("Baca dengan HP ini", "Baca di station saja")
    )


def hp_ready():
    body = (
        stage(
            "ready",
            "Tempelkan kartu ke belakang HP",
            "Dekat kamera, tahan diam sampai HP bergetar.",
            count("1.47", 89),
        )
        + who()
        + '<section class="nb-sec"><ol class="nb-steps">'
        "<li>Lepas casing HP yang tebal atau berbahan logam.</li>"
        "<li>Tempelkan KTM rata di bagian belakang, dekat kamera.</li>"
        "<li>Kartu tersimpan otomatis begitu terbaca.</li></ol></section>"
    )
    return pushed(
        "Daftarkan kartu",
        body,
        bar("Batalkan pembacaan", None, icon="", kind="btn--secondary"),
    )


def hp_reading():
    body = (
        stage(
            "reading",
            "Membaca kartu",
            "Jangan angkat kartu dulu.",
            count("1.32", 77),
        )
        + who()
        + '<section class="nb-sec"><ul class="nb-check" aria-live="polite">'
        f'<li class="done">{OK}Kartu terdeteksi</li>'
        f'<li class="now">{NOW}Memeriksa kartu di server</li>'
        f"<li>{TODO}Menyimpan ke Budi Santoso</li></ul></section>"
    )
    return pushed(
        "Daftarkan kartu",
        body,
        bar("Batalkan pembacaan", None, icon="", kind="btn--secondary"),
    )


def hp_done():
    body = (
        stage(
            "done",
            "Kartu terdaftar",
            "Budi Santoso sekarang bisa membuka sesi pinjam di station dengan kartu ini.",
        )
        + '<section class="nb-sec"><dl class="nb-dl">'
        "<dt>Pemilik</dt><dd>Budi Santoso<small>13321045</small></dd>"
        "<dt>Nomor kartu</dt><dd>•• •• 3F 9A</dd>"
        "<dt>Jenis</dt><dd>KTM</dd>"
        '<dt>Sidik chip</dt><dd class="nb-pending">Menunggu<small>Disimpan saat kartu pertama kali ditempel di station</small></dd>'
        "<dt>Dibaca dengan</dt><dd>HP ini<small>18 Des, 10.42</small></dd>"
        "</dl></section>"
    )
    return pushed("Kartu terdaftar", body, bar("Selesai", None, icon=""), left="")


def hp_used():
    extra = '<span class="nb-err">KARTU DITOLAK</span>'
    body = (
        stage(
            "used",
            "Kartu ini sudah dipakai",
            "Kartu sudah terdaftar atas nama peminjam lain. Satu kartu hanya untuk satu orang.",
            extra,
        )
        + who()
        + '<section class="nb-sec"><h2>Yang bisa dilakukan</h2><ol class="nb-steps">'
        "<li>Pastikan ini kartu milik Budi Santoso sendiri, bukan kartu teman.</li>"
        "<li>Kalau kartu memang milik Budi, lepas dulu dari pemilik lama lewat Peminjam, Kelola, Lepas kartu.</li></ol></section>"
    )
    return pushed(
        "Daftarkan kartu", body, bar("Baca kartu lain", "Kembali ke Peminjam")
    )


def hp_off():
    extra = '<span class="nb-err">NFC TIDAK AKTIF</span>'
    body = (
        stage(
            "off",
            "NFC HP ini mati",
            "Nyalakan NFC di Pengaturan, lalu kembali ke sini.",
            extra,
        )
        + '<section class="nb-sec"><h2>Menyalakan NFC</h2><ol class="nb-steps">'
        "<li>Tarik panel atas layar, ketuk ikon NFC.</li>"
        "<li>Atau buka Pengaturan, Perangkat terhubung, NFC.</li></ol>"
        f'<div class="nb-note">{INFO.replace("<svg", "<svg")}<span><b>HP tidak punya NFC, atau iPhone?</b> Baca dengan HP hanya jalan di HP Android: aplikasi TPT RFID atau Chrome. Pakai Baca di station.</span></div></section>'
    )
    return pushed(
        "Daftarkan kartu",
        body,
        bar("Coba lagi", "Baca di station saja", icon=""),
    )


def hp_timeout():
    body = (
        stage(
            "timeout",
            "Waktu baca habis",
            "Kartu belum terbaca dalam 2 menit. Belum ada yang disimpan.",
            count("0.00", 0, "waktu habis"),
        )
        + who()
        + '<section class="nb-sec"><h2>Supaya terbaca</h2><ol class="nb-steps">'
        "<li>Geser kartu pelan di sekitar kamera; letak antena tiap HP berbeda.</li>"
        "<li>Tahan 2 detik tanpa digerakkan.</li></ol></section>"
    )
    return pushed("Daftarkan kartu", body, bar("Baca lagi", "Baca di station saja"))


# ---------------------------------------------------------------- Peminjam list + unbind
PEOPLE = [  # name, nim, card, loan
    ("Budi Santoso", "13321045", True, None),
    (
        "Siti Rahmawati",
        "13322007",
        True,
        ("Multimeter #2", "Batas 18 Des, 16.00", False),
    ),
    ("Dimas Pratama", "13323110", False, None),
    ("Ahmad Fauzi", "13321102", True, ("Solder #1", "Terlambat sejak 16 Des", True)),
    ("Nadia Putri", "13322045", False, None),
    ("Rizky Hidayat", "13323017", True, None),
]


def rows(unbound=None, hl=None):
    out = ""
    for n, nim, card, loan in PEOPLE:
        if n == unbound:
            card = False
        if loan:
            l2 = f'<span class="{"late" if loan[2] else ""}">{loan[0]} · {loan[1]}</span>'
        elif card:
            l2 = f'<span style="color:var(--c-brand)">{CARD_ICON}</span><span>Kartu terdaftar</span>'
        else:
            l2 = '<span class="warn">Belum ada kartu</span>'
        cls = ' class="is-hl"' if n == hl else ""
        out += f'<li{cls}><div><strong>{n}<small>{nim}</small></strong><div class="l2">{l2}</div></div>{CHEV}</li>'
    return out


def peminjam(unbound=None, hl=None, overlay="", toast=""):
    chips = "".join(
        f'<button type="button" class="chip"{" aria-pressed=" + chr(34) + "true" + chr(34) if c == "Semua" else ""}>{c}{"<small>" + str(k) + "</small>" if k else ""}</button>'
        for c, k in (
            ("Semua", ""),
            ("Meminjam", ""),
            ("Terlambat", ""),
            ("Tanpa kartu", ""),
        )
    )
    action = (
        '<a class="ptop__action" href="#" aria-label="Daftar mahasiswa">+ Daftar</a>'
    )
    return (
        f'<div class="app">{ptop("Peminjam", action=action)}{tabbar("Peminjam")}<main class="app-main"><div class="page page--admin">'
        '<div class="atabs m-tabs" role="tablist" aria-label="Jenis peminjam"><a href="#" role="tab" aria-selected="true">Mahasiswa</a><a href="#" role="tab" aria-selected="false">Non-mahasiswa</a></div>'
        f'<div class="nb-headrow"><span>6 mahasiswa · 4 dengan kartu</span><button type="button" class="nb-textbtn" aria-haspopup="dialog">{LIST_ICON}Daftar NIM</button></div>'
        '<div class="nb-search"><label class="visually-hidden" for="s">Cari</label><input class="input input--sm" id="s" type="search" placeholder="Nama, NIM, atau email"></div>'
        f'<div class="nb-chips"><div class="nb-chips__row" role="group" aria-label="Tampilkan">{chips}</div></div>'
        f'<ul class="nb-list">{rows(unbound, hl)}</ul>{credit()}'
        f"</div></main>{toast}{overlay}</div>"
    )


def hp_peminjam():
    return peminjam()


def kelola_sheet():
    return (
        '<div class="nb-scrim" aria-hidden="true"></div><div class="nb-sheet" role="dialog" aria-label="Kelola Budi Santoso"><div class="sheet__grab" aria-hidden="true"></div>'
        f'<div class="nb-sheet__head">{mini_card()}<div><strong>Budi Santoso</strong><span>13321045 · Kartu •• •• 3F 9A</span><span>Terdaftar 12 Des, dari HP</span></div></div>'
        '<ul class="nb-menu">'
        "<li><b>Reset sidik kartu</b><span>Station menyimpan ulang chip pada tempelan berikutnya</span></li>"
        '<li class="new"><b>Lepas kartu</b><span>Kartu bisa didaftarkan lagi, ke Budi atau orang lain</span></li>'
        '<li class="sep danger"><b>Hapus mahasiswa</b><span>Riwayat peminjaman tetap tersimpan</span></li></ul></div>'
    )


def lepas_sheet():
    return (
        '<div class="nb-scrim" aria-hidden="true"></div><div class="nb-sheet" role="alertdialog" aria-labelledby="lp-t" aria-describedby="lp-d"><div class="sheet__grab" aria-hidden="true"></div>'
        f'<div class="nb-sheet__head">{mini_card()}<div><strong>Kartu •• •• 3F 9A</strong><span>milik Budi Santoso · 13321045</span></div></div>'
        '<h2 id="lp-t" style="margin-top:16px">Lepas kartu dari Budi Santoso?</h2>'
        '<p id="lp-d">Kartu ini tidak bisa lagi membuka sesi pinjam di station. Setelah dilepas, kartu bisa didaftarkan lagi ke siapa saja. Riwayat peminjaman Budi tetap tersimpan.</p>'
        '<div class="nb-sheet__btns"><button type="button" class="btn btn--danger">Lepas kartu</button><button type="button" class="btn btn--secondary">Batal</button></div></div>'
    )


def hp_kelola():
    return peminjam(hl="Budi Santoso", overlay=kelola_sheet())


def hp_lepas():
    return peminjam(hl="Budi Santoso", overlay=lepas_sheet())


def hp_lepas_done():
    toast = '<div class="nb-toast" role="status"><span>Kartu Budi Santoso dilepas.</span><a href="#">Daftarkan kartu</a></div>'
    return peminjam(unbound="Budi Santoso", hl="Budi Santoso", toast=toast)


# ---------------------------------------------------------------- Tes NFC HP
def nfctest(supported=True):
    if supported:
        top = (
            '<div class="nb-stage" style="margin-top:-16px">'
            + ill("ready")
            + '<p class="nb-stage__title">Tempelkan kartu ke belakang HP</p><p class="nb-stage__sub" role="status">Sedang membaca. Tempel kartu lain untuk mengetes lagi.</p>'
            '<div class="nb-runbar"><button type="button" class="btn btn--onDark">Berhenti</button></div></div>'
            '<div class="nb-stack" style="margin-top:16px"><p class="notice">Halaman ini hanya mengetes apakah HP ini bisa membaca kartu. Tidak ada yang dikirim ke server atau disimpan.</p></div>'
        )
        log = (
            '<ul class="nb-log">'
            '<li><time>10.44.08</time><div><b>Kartu terbaca</b>UID <code>04:A1:B2:C3:3F:9A</code><div class="nb-tags"><span>NfcA</span><span>MifareClassic</span><span>NdefFormatable</span></div></div></li>'
            '<li><time>10.43.51</time><div><b>Kartu terbaca, tidak bisa dipakai di station</b>UID <code>3B:9C:11:07</code><div class="nb-tags"><span>NfcB</span><span>IsoDep</span></div></div></li>'
            "<li><time>10.43.40</time><div><b>Mulai membaca</b>Aplikasi Android TPT RFID</div></li></ul>"
        )
        meta = "3 kejadian"
    else:
        top = (
            '<div class="nb-stack">'
            '<p class="notice">Halaman ini hanya mengetes apakah HP ini bisa membaca kartu. Tidak ada yang dikirim ke server atau disimpan.</p>'
            '<p class="notice notice--warn">Browser ini tidak mendukung Web NFC. Pakai Chrome di HP Android (lewat HTTPS) atau aplikasi Android TPT RFID.</p></div>'
        )
        log = '<p class="nb-empty">Belum ada kartu dibaca.</p>'
        meta = ""
    return (
        f'<div class="app">{ptop("Tes NFC HP")}{tabbar("Lainnya")}<main class="app-main"><div class="page page--admin">'
        f'{top}<div class="nb-h"><h2>Hasil baca</h2><span>{meta}</span></div>{log}{credit()}</div></main></div>'
    )


# ---------------------------------------------------------------- PC
def k_header():
    groups = {
        "Alat": ["Alat di rak", "Tambah alat"],
        "Peminjam": ["Peminjam", "Daftar mahasiswa", "Daftar non-mahasiswa"],
        "Lainnya": ["Riwayat", "Analitik", "Keamanan", "Perekaman UHF"],
    }
    nav = "".join(
        f'<details class="knav__item{" is-current" if g == "Peminjam" else ""}"><summary>{g}</summary><div class="knav__panel">'
        + "".join(f'<a href="#">{n}</a>' for n in items)
        + "</div></details>"
        for g, items in groups.items()
    )
    return (
        f'<header class="topbar topbar--admin topbar--kiosk"><a class="topbar__brand kbrand" href="#"><img class="orbit" src="{ORBIT}" alt="Orbit" width="246" height="73"></a>'
        f'<nav class="knav" aria-label="Menu admin">{nav}</nav><span class="topbar__clock num">10.42</span>'
        '<a class="btn btn--danger topbar__exit" href="#">Keluar</a></header>'
    )


def pc_bind():
    st = (
        '<div class="nb-stage">'
        + ill("station")
        + '<p class="nb-stage__title">Tempelkan kartu ke pembaca di station</p>'
        '<p class="nb-stage__sub">Minta Budi menempelkan kartunya di station. Halaman ini menyimpan begitu kartu terbaca.</p>'
        + count("1.32", 77)
        + "</div>"
    )
    side = (
        '<div class="nb-pc__side">'
        + who()
        + '<section class="nb-sec"><h2>Jenis kartu</h2>'
        + seg()
        + '<p class="nb-hint">Tidak punya KTM: kartu NFC lain dipakai dan hanya berlaku untuk NIM ini.</p></section>'
        '<section class="nb-sec"><h2>Langkah</h2><ol class="nb-steps">'
        "<li>Budi berdiri di depan station dengan kartunya.</li>"
        "<li>Kartu ditempel di pembaca kartu station sampai berbunyi.</li>"
        "<li>Status di kiri berubah jadi Kartu terdaftar.</li></ol></section></div>"
    )
    return (
        f'<div class="app">{k_header()}<main class="app-main"><div class="page page--admin">'
        '<a class="pback" href="#"><span aria-hidden="true">‹</span> Kembali</a>'
        '<div class="page-head"><div><h1>Daftarkan kartu</h1><p>Budi Santoso (13321045)</p></div></div>'
        f'<div class="nb-pc">{st}{side}</div>'
        '<div class="nb-pc__foot"><p>Batas baca 2 menit. Tidak ada yang disimpan sebelum kartu terbaca.</p>'
        '<div class="form__actions"><a href="#">Batal</a><button type="button" class="btn btn--secondary">Ulangi pembacaan</button></div></div>'
        "</div></main></div>"
    )


# ----------------------------------------------------------------------------------------------
BOARDS = [  # name, w, h, title, fn
    ("HPKartuMulai", 390, 844, "HP · Daftarkan kartu, mulai", hp_start),
    ("HPKartuSiap", 390, 844, "HP · Siap baca, tempel kartu", hp_ready),
    ("HPKartuBaca", 390, 844, "HP · Membaca kartu", hp_reading),
    ("HPKartuBerhasil", 390, 844, "HP · Kartu terdaftar", hp_done),
    ("HPKartuDipakai", 390, 844, "HP · Gagal: kartu sudah dipakai", hp_used),
    ("HPKartuNfcMati", 390, 844, "HP · Gagal: NFC mati atau tidak ada", hp_off),
    ("HPKartuHabis", 390, 844, "HP · Gagal: waktu baca habis", hp_timeout),
    ("HPKartuKelola", 390, 844, "HP · Kelola, ada Lepas kartu", hp_kelola),
    ("HPKartuLepas", 390, 844, "HP · Lepas kartu, konfirmasi", hp_lepas),
    ("HPKartuLepasSelesai", 390, 844, "HP · Kartu dilepas", hp_lepas_done),
    (
        "HPPeminjamChip",
        390,
        844,
        "HP · Peminjam, chip dan Daftar NIM dirapikan",
        hp_peminjam,
    ),
    ("HPTesNfc", 390, 844, "HP · Tes NFC HP, sedang membaca", lambda: nfctest(True)),
    (
        "HPTesNfcTidak",
        390,
        844,
        "HP · Tes NFC HP, browser tidak mendukung",
        lambda: nfctest(False),
    ),
    ("PCKartuDaftar", 1440, 1000, "PC · Daftarkan kartu lewat station", pc_bind),
]


def css(fonts_local):
    out = []
    for f in ["tokens.css", "ui.css", "pages.css", "phone-native.css"]:
        t = open(REPO + "css/" + f).read()
        for name, blob in FONTS.items():
            t = t.replace(
                "../fonts/" + name, (REPO + "fonts/" + name) if fonts_local else blob
            )
        out.append(t.replace("html[data-variant] ", "html "))
    return "\n".join(out)


def assets(html, local):
    def sub(m):
        path = m.group(1)
        return (
            REPO + path[len("/static/") :] if local else BLOBS[os.path.basename(path)]
        )

    return re.sub(r'(/static/[^"\')\s]+)', sub, html)


def main():
    for d in ("site", "root/project", "shots"):
        os.makedirs(os.path.join(S, d), exist_ok=True)
    open(os.path.join(S, "site/a.css"), "w").write(css(True))
    open(os.path.join(S, "nfc-bundle.css"), "w").write(css(False))
    bundle = BLOBS.get("nfc-bundle.css")
    for name, w, h, title, fn in BOARDS:
        body = fn()
        wrap = (
            f'<div class="board-hp" style="height:{h}px">'
            if w < 600
            else f'<div style="width:{w}px">'
        )
        open(os.path.join(S, "site", name + ".html"), "w").write(
            '<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Orbit</title>'
            f'<link rel="stylesheet" href="a.css"><style>body{{margin:0}}{EXTRA}</style></head><body>{wrap}{assets(body, True)}</div></body></html>'
        )
        if not bundle:
            continue
        open(os.path.join(S, "root/project", name + ".dc.html"), "w").write(
            f'<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n<script src="./support.js"></script>\n'
            f'<link rel="stylesheet" href="{bundle}">\n</head>\n<body>\n<x-dc>\n<helmet>\n<style>\nbody{{margin:0}}\na{{color:#0a464e}}a:hover{{color:#062f34}}\n{EXTRA}\n</style>\n</helmet>\n'
            f"{wrap}\n{assets(body, False)}\n</div>\n</x-dc>\n"
            f'<script type="text/x-dc" data-dc-script data-props=\'{{"$preview":{{"width":{w},"height":{h}}}}}\'>\nclass Component extends DCLogic {{\n  renderVals() {{\n    return {{}};\n  }}\n}}\n</script>\n</body>\n</html>\n'
        )


main()
