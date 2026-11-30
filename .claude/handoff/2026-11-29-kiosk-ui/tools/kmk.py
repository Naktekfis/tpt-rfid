"""Student kiosk screens (templates/kiosk.html + kiosk.js output) as canvas artboards.
Usage: kmk.py <Board> <fn> <title> [css-blob]"""

import json
import sys

S = "/tmp/claude-1000/-home-ahmad-tpt-rfid/848e7023-643a-4d13-81fe-3a7540331462/scratchpad"
CSS = sys.argv[4] if len(sys.argv) > 4 else "/_blob/d4b112f7a03da1e09b96501e8604dd02"
ITB, TF = (
    "/_blob/58fd655799cd713a49a361742b66ed29",
    "/_blob/8f721171e2ef0f87ce3a3da17eb1be03",
)
HERO = "/_blob/8f4608e672b9613282172bc04de2fbcb"
LABEL = {
    "present": "Di rak",
    "borrowed": "Dipinjam",
    "overdue": "Terlambat",
    "missing": "Hilang",
}
CLS = {
    "present": "",
    "borrowed": "",
    "overdue": "status--warn",
    "missing": "status--danger",
}

# Sample rack, same story as the admin pages. Units: (kind, detail line)
RACK = [
    ("Obeng plus", "OP", [("present", ""), ("present", ""), ("present", "")]),
    (
        "Tang potong",
        "TP",
        [
            ("present", ""),
            ("overdue", "Dimas Pratama · batas 28 Nov, 12.00"),
            ("present", ""),
        ],
    ),
    ("Multimeter", "MM", [("present", ""), ("missing", "Tidak terbaca sejak 13.58")]),
    (
        "Jangka sorong",
        "JS",
        [
            ("borrowed", "Siti Rahmawati · batas 30 Nov, 16.00"),
            ("present", ""),
            ("present", ""),
        ],
    ),
    ("Solder", "SO", [("present", ""), ("present", ""), ("present", "")]),
    ("Kunci L set", "KL", [("present", "")] * 4),
]
PRESENT = sum(k == "present" for r in RACK for k, _ in r[2])
TOTAL = f"{PRESENT} dari {sum(len(r[2]) for r in RACK)} unit"


def brand():
    return (
        f'<span class="brandbar__brand kbrand"><img class="kbrand__logo" src="{ITB}" alt="Institut Teknologi Bandung">'
        f'<span class="kbrand__rule" aria-hidden="true"></span><img class="kbrand__logo" src="{TF}" alt="Teknik Fisika ITB">'
        '<span class="kbrand__text"><span>Lab Fabrikasi</span><span>TF ITB</span></span></span>'
    )


def units(r, small=False, session=False):
    out = []
    for k, _ in r[2]:
        k = (
            "borrowed" if session and k == "overdue" else k
        )  # session view: late shows as borrowed, to keep it short
        out.append(
            f'<span class="unit-mark unit-mark--{k}" role="img" aria-label="{r[0]}: {LABEL[k].lower()}"></span>'
        )
    return (
        f'<div class="units{" units--sm" if small else ""}">' + "".join(out) + "</div>"
    )


def present(r):
    return sum(k == "present" for k, _ in r[2])


def photo(ini, size):
    return f'<div class="tool-photo tool-photo--{size}"><span class="tool-photo__initials" aria-hidden="true">{ini}</span></div>'


def legend(kinds):
    return "".join(
        f'<span class="legend__item"><span class="unit-mark unit-mark--{k}" aria-hidden="true"></span>{LABEL[k].lower()}</span>'
        for k in kinds
    )


def detail_box(i, r):
    rows = ""
    for n, (k, extra) in enumerate(r[2], 1):
        sub = f'<span class="sub">{extra}</span>' if extra else ""
        rows += (
            f'<li><span class="unit-mark unit-mark--{k}" aria-hidden="true"></span><span class="kdetail__unit">#{n}</span>'
            f'<span class="kdetail__status"><span class="status {CLS[k]}">{LABEL[k]}</span>{sub}</span></li>'
        )
    return f"""<sc-if value="{{{{show{i}}}}}" hint-placeholder-val="{{{{false}}}}">
<div class="kdetail__scrim" onClick="{{{{close}}}}" aria-hidden="true"></div>
<div class="kdetail" role="dialog" aria-modal="true" aria-labelledby="kdetail-{i}">
    <div class="kdetail__head">{photo(r[1], "sm")}<div><h2 id="kdetail-{i}">{r[0]}</h2><p>{present(r)} dari {len(r[2])} di rak</p></div></div>
    <ul class="kdetail__list">{rows}</ul>
    <button type="button" class="btn btn--primary btn--lg kdetail__close" onClick="{{{{close}}}}">Tutup</button>
</div>
</sc-if>"""


def idle_side(text_html):
    return f'''<div class="side">
            <div class="brandbar">{brand()}<span class="brandbar__clock num">14.32</span></div>
            <div class="side__visual side__hero"><img src="{HERO}" alt="Kampus Institut Teknologi Bandung"></div>
            <div class="side__text" aria-live="polite">{text_html}</div>
            <ol class="kiosk-steps" aria-label="Cara meminjam dan mengembalikan">
                <li><span>1</span> Tempelkan KTM</li><li><span>2</span> Ambil atau kembalikan alat</li><li><span>3</span> Tekan Selesai</li>
            </ol>
        </div>'''


def idle_rack():
    items = "".join(
        f'<li><button type="button" class="rack-item rack-item--btn" onClick="{{{{open{i}}}}}" aria-haspopup="dialog">{photo(r[1], "sm")}'
        f'<span class="rack-item__text"><span class="rack-item__name">{r[0]}</span>{units(r)}'
        f'<span class="count">{present(r)} dari {len(r[2])}</span></span></button></li>'
        for i, r in enumerate(RACK)
    )
    return f"""<div class="rack">
            <div class="section-head"><h2>Di rak sekarang</h2><span class="section-head__meta">{TOTAL}</span></div>
            <ul class="rack-list">{items}</ul>
            <div class="legend">{legend(["present", "borrowed", "overdue", "missing"])}</div>
            <div class="rack__foot"><span class="rack__hint"><strong>Ketuk alat untuk melihat detail</strong><span>Pinjaman berlaku 1 hari</span></span><a class="rack__admin" href="#">Admin</a></div>
        </div>"""


def idle_screen(text_html):
    boxes = "".join(detail_box(i, r) for i, r in enumerate(RACK))
    return (
        f'<section class="screen screen--idle">{idle_side(text_html)}{idle_rack()}</section>{boxes}',
        "idle",
        True,
    )


def home():
    return idle_screen(
        '<div class="stack-sm"><p class="eyebrow">Peminjaman mandiri</p><h1 class="hero">Tempelkan KTM untuk mulai</h1>'
        '<p class="hero-sub">Gunakan KTM atau kartu yang didaftarkan. Tunggu sampai nama Anda muncul, lalu angkat KTM.</p></div>'
    )


def refused(title, sub):
    body, _, inter = idle_screen(
        f'<div class="unknown"><div class="stack-sm"><h1 class="hero">{title}</h1><p class="hero-sub">{sub}</p></div>'
        '<div class="unknown__actions"><span class="hero-note num">Kembali ke Home dalam 4 detik</span></div></div>'
    )
    return body, "unknown_card", inter


def unknown():
    # Also shown for a chip mismatch (cloned UID): one message, so a copy learns nothing. Admin still logs the mismatch.
    return refused(
        "Kartu belum terdaftar", "Silakan bertemu Pak Indra untuk mendaftarkan kartu."
    )


def paused():
    return refused(
        "Peminjaman ditutup sementara",
        "Rak sedang dipakai untuk pengukuran. Silakan bertemu Pak Indra.",
    )


def txn(name, ini, meta, muted, time):
    m = " txn__meta--muted" if muted else ""
    return (
        f'<li class="txn">{photo(ini, "lg")}<div class="txn__text"><div class="txn__name">{name}</div>'
        f'<div class="txn__meta{m}">{meta}</div></div><span class="txn__time num">{time}</span></li>'
    )


def session_screen(summary):
    rows = txn(
        "Jangka sorong #1",
        "JS",
        "Diambil · kembalikan paling lambat Senin 30 November, 16.00",
        False,
        "16.00",
    ) + txn("Multimeter #1", "MM", "Dikembalikan", True, "15.58")
    title = "Selesai. Terima kasih, Siti Rahmawati" if summary else "Riwayat sesi"
    grid = "".join(
        f'<li class="rack-tile">{photo(r[1], "md")}<div class="rack-tile__name">{r[0]}</div>{units(r, True, True)}</li>'
        for r in RACK
    )
    if summary:
        copy = '<p class="side__copy">Transaksi Anda sudah tercatat.</p>'
        bottom = '<div class="side__bottom"><p class="side__countdown num">Kembali ke Home dalam 3 detik</p></div>'
    else:
        copy = '<p class="side__copy">Ambil alat dari rak untuk meminjam. Letakkan kembali untuk mengembalikan.</p>'
        bottom = (
            '<div class="side__bottom"><p class="side__countdown num">Sesi selesai otomatis dalam <strong>1.45</strong></p>'
            '<button type="button" class="btn btn--on-dark btn--lg btn--block">Selesai</button>'
            '<button type="button" class="btn btn--on-dark-secondary btn--block">Bukan saya</button></div>'
        )
    html = f"""<section class="screen screen--session">
        <div class="side side--narrow">
            <div class="brandbar">{brand()}<span class="brandbar__clock num">16.00</span></div>
            <p class="side__copy">Sesi KTM</p>
            <div class="stack-xs"><span class="side__name">Siti Rahmawati</span><span class="side__nim num">13322007</span></div>
            {copy}{bottom}
        </div>
        <div class="session-main">
            <div class="session-lists" aria-live="polite"><h1 class="txn-group__title">{title}</h1><ul class="txn-list">{rows}</ul></div>
            <div class="rack-grid-wrap">
                <div class="section-head section-head--sm"><h2>Di rak</h2><span class="section-head__meta">{TOTAL}</span></div>
                <ul class="rack-grid">{grid}</ul>
                <div class="session-foot"><div class="legend">{legend(["present", "borrowed", "missing"])}</div></div>
            </div>
        </div>
    </section>"""
    return html, "summary" if summary else "session", False


def session():
    return session_screen(False)


def summary():
    return session_screen(True)


def alarm():
    base, _, _ = home()
    base = base[: base.index("<sc-if")]  # no detail boxes under the alarm
    nfc = (
        '<svg class="nfc-panel__card" viewBox="0 0 240 160" fill="none"><rect x="8" y="8" width="224" height="144" rx="14" stroke="currentColor" stroke-width="5"></rect>'
        '<rect x="35" y="45" width="44" height="34" rx="5" stroke="currentColor" stroke-width="4"></rect>'
        '<path d="M127 52 Q155 80 127 108 M147 35 Q192 80 147 125 M108 68 Q119 80 108 92" stroke="currentColor" stroke-width="5" stroke-linecap="round"></path></svg>'
    )
    ov = f"""<div class="alarm overlay" role="alertdialog" aria-labelledby="alarm-title">
    <div class="alarm__side">
        <div class="brandbar">{brand()}<span class="brandbar__clock num">13.58</span></div>
        <div class="side__visual nfc-panel" aria-hidden="true">{nfc}</div>
        <div class="stack-sm"><h2 class="hero" id="alarm-title">Alat diambil tanpa verifikasi</h2>
            <p class="hero-sub alarm__look">Peminjam: tempelkan KTM untuk mencatat peminjaman.</p></div>
    </div>
    <div class="alarm__main">
        <strong class="alarm__bar-title">Alat diambil tanpa verifikasi</strong>
        <div class="section-head alarm__head"><h2>Belum tercatat</h2><span class="section-head__meta">1 alat</span></div>
        <ul class="alarm__list"><li class="alarm__item">{photo("MM", "lg")}<div class="txn__text"><div class="txn__name">Multimeter #2</div><div class="alarm__since">sejak 13.58</div></div></li></ul>
        <p class="alarm__text">Alat diambil tanpa sesi KTM. Kembalikan alat, atau tempelkan KTM dalam 30 detik untuk mencatat peminjaman. Alarm tetap tercatat untuk Pak Indra.</p>
        <div class="alarm__admin">
            <button type="button" class="btn btn--primary">Tutup</button>
            <button type="button" class="btn btn--secondary">Admin</button>
        </div>
    </div>
</div>"""
    return base + ov, "idle", False


SCRIPT_TAP = """class Component extends DCLogic {
  constructor(props) {
    super(props);
    this.state = { open: null };
  }
  renderVals() {
    const self = this;
    // Which tool's detail box is open; "detail" prop opens one for a static state artboard.
    const open = this.state.open === null ? (this.props.detail ?? -1) : this.state.open;
    const vals = { close: function () { self.setState({ open: -1 }); } };
    for (let i = 0; i < %d; i++) {
      vals['show' + i] = open === i;
      vals['open' + i] = (function (n) { return function () { self.setState({ open: n }); }; })(i);
    }
    return vals;
  }
}"""
SCRIPT_STATIC = """class Component extends DCLogic {
  renderVals() {
    return {};
  }
}"""


def page(title, body, state, interactive):
    props = {"$preview": {"width": 1360, "height": 768}}
    if interactive:
        props = {
            "detail": {"editor": "int", "default": -1, "min": -1, "max": len(RACK) - 1},
            **props,
        }
    script = SCRIPT_TAP % len(RACK) if interactive else SCRIPT_STATIC
    return f'''<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>Kiosk · {title}</title>
<script src="./support.js"></script>
<link rel="stylesheet" href="{CSS}">
</head>
<body>
<x-dc>
<helmet>
<style>
body{{margin:0}}
a{{color:#005aab}}a:hover{{color:#003f7a}}
</style>
</helmet>
<div class="app" style="width: 1360px; height: 768px; min-height: 0; overflow: hidden; position: relative;">
<div id="banners"></div>
<main class="app-main" style="height: 100%;">
<div class="kiosk" data-state="{state}" style="height: 100%;">
{body}
</div>
</main>
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{json.dumps(props)}'>
{script}
</script>
</body>
</html>
'''


if __name__ == "__main__":
    name, fn, title = sys.argv[1], sys.argv[2], sys.argv[3]
    body, state, inter = globals()[fn]()
    open(f"{S}/c/project/{name}.dc.html", "w").write(page(title, body, state, inter))
