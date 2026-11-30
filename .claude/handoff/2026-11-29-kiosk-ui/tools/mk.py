"""Build kiosk admin artboards from Flask-rendered pages (scratchpad/r) + sample rows."""

import re
import sys

S = "/tmp/claude-1000/-home-ahmad-tpt-rfid/848e7023-643a-4d13-81fe-3a7540331462/scratchpad"
PH = "/_blob/72e77d581a30860e6cba3c5ac173bd39"
MENU = (
    '<button type="button" class="btn btn--secondary btn--sm rowmenu__button" aria-haspopup="menu" '
    'aria-expanded="false">Kelola <span class="rowmenu__caret" aria-hidden="true">▾</span></button>'
)
MUTED = '<span class="muted">-</span>'


def page_body(name):
    src = open(f"{S}/r/{name}.html").read()
    body = src[
        src.find('<div class="page-head">') : src.find('<footer class="site-foot">')
    ]
    body = re.sub(r'<div class="load-notice"[^>]*hidden></div>\s*', "", body)
    return body.replace("data-tab-root>", ">")


def wrap(body, title, page, fixed=False):
    tpl = open(f"{S}/c/project/KioskRingkasan.dc.html").read()
    a, b = (
        tpl.find('<section class="dash-hero"'),
        tpl.find('<footer class="site-foot">'),
    )
    out = tpl[:a] + body + tpl[b:]
    out = out.replace(
        "<title>Kiosk · Ringkasan</title>", f"<title>Kiosk · {title}</title>"
    )
    out = out.replace('page="" hint-size', f'page="{page}" hint-size')
    if not fixed:
        out = out.replace(
            'style="width: 1360px; height: 768px; min-height: 0; overflow: hidden;"',
            'style="width: 1360px;"',
        )
    return out


def person(n, nim):
    return (
        f'<div class="person-cell"><img src="{PH}" alt=""><div><span>{n}</span>'
        f'<span class="sub">{nim}</span></div></div>'
    )


def stat(kind, label, cls=""):
    return (
        f'<span class="legend__item"><span class="unit-mark unit-mark--{kind}" aria-hidden="true"></span>'
        f'<span class="status {cls}">{label}</span></span>'
    )


def alat():
    body = page_body("monitor").replace('href="/admin/input_tool"', 'href="#"')
    body = body.replace('id="updated"></span>', 'id="updated">Diperbarui 14.32</span>')
    alarms = (
        '<tr><td><strong>Multimeter #2</strong></td><td class="num">29 Nov 2026, 13.58</td>'
        '<td class="actions"><button type="button" class="btn btn--danger btn--sm">Matikan alarm</button></td></tr>'
    )
    unver = (
        '<tr><td><strong>Obeng plus #3</strong></td><td>Ahmad Fauzi</td><td class="num">29 Nov 2026, 11.20</td>'
        '<td class="actions"><button type="button" class="btn btn--secondary btn--sm">Verifikasi</button></td></tr>'
    )
    tools = [
        (
            "Jangka sorong #1",
            "0011",
            ("Siti Rahmawati", "13322007"),
            "29 Nov, 16.00",
            "30 Nov, 16.00",
            False,
            stat("borrowed", "Dipinjam"),
        ),
        (
            "Tang potong #2",
            "0022",
            ("Dimas Pratama", "13323110"),
            "27 Nov, 12.00",
            "28 Nov, 12.00",
            True,
            stat("overdue", "Terlambat", "status--warn"),
        ),
        (
            "Multimeter #2",
            "0032",
            None,
            "",
            "",
            False,
            stat("missing", "Hilang", "status--danger"),
        ),
        ("Multimeter #1", "0031", None, "", "", False, stat("present", "Di rak")),
        ("Obeng plus #1", "0041", None, "", "", False, stat("present", "Di rak")),
        ("Obeng plus #3", "0043", None, "", "", False, stat("present", "Di rak")),
        ("Solder #1", "0051", None, "", "", False, stat("present", "Di rak")),
        ("Kunci L set #1", "0061", None, "", "", False, stat("present", "Di rak")),
    ]
    rows = ""
    for n, epc, p, b, d, late, st in tools:
        due_cls = "num status status--warn" if late else "num"
        who = person(*p) if p else MUTED
        rows += (
            f'<tr><td><strong>{n}</strong><span class="sub num">E28068940000501234AB{epc}</span></td>'
            f'<td>{who}</td><td class="num">{b}</td><td class="{due_cls}">{d}</td><td>{st}</td>'
            f'<td class="actions">{MENU}</td></tr>'
        )
    body = body.replace('<tr><td class="empty" colspan="3">Memuat…</td></tr>', alarms)
    body = body.replace('<tr><td class="empty" colspan="4">Memuat…</td></tr>', unver)
    body = body.replace('<tr><td class="empty" colspan="6">Memuat…</td></tr>', rows)
    body = body.replace('id="alarms-count"></span>', 'id="alarms-count">1 alarm</span>')
    body = body.replace(
        'id="unverified-count"></span>', 'id="unverified-count">1 alat</span>'
    )
    body = body.replace(
        'id="loans-count"></span>',
        'id="loans-count">2 dipinjam · 1 terlambat · 8 alat</span>',
    )
    return wrap(body, "Alat di rak", "Alat di rak")


def riwayat():
    body = page_body("history")
    body = body.replace('id="start-date" type="date"', 'id="start-date" type="date" value="2026-10-31"')
    body = body.replace('id="end-date" type="date"', 'id="end-date" type="date" value="2026-11-29"')
    body = body.replace('id="history-count"></span>', 'id="history-count">6 peminjaman · 31 Okt – 29 Nov 2026</span>')
    # Decided 2026-11-29: reminders at H and H+1 (was H and H+2).
    body = body.replace("Otomatis saat batas waktu tiba dan 2 hari setelahnya", "Otomatis saat batas waktu tiba dan 1 hari setelahnya")
    st = {
        "b": '<span class="status">Dipinjam</span>',
        "o": '<span class="status status--warn">Terlambat</span>',
        "r": '<span class="status status--muted">Dikembalikan</span>',
        "u": '<span class="status status--muted">Dikembalikan</span><span class="sub status status--warn">belum diverifikasi</span>',
        "x": '<span class="status status--muted">Dikembalikan</span><span class="sub">oleh Ahmad Fauzi</span>',
    }
    hist = [
        ("29 Nov 2026, 16.00", "Siti Rahmawati", "13322007", "Jangka sorong #1", "30 Nov 2026, 16.00", False, "-", "b"),
        ("28 Nov 2026, 10.15", "Ahmad Fauzi", "13321045", "Obeng plus #3", "29 Nov 2026, 10.15", False, "29 Nov 2026, 11.20", "u"),
        ("27 Nov 2026, 12.00", "Dimas Pratama", "13323110", "Tang potong #2", "28 Nov 2026, 12.00", True, "-", "o"),
        ("26 Nov 2026, 09.40", "Nadia Putri", "13324058", "Solder #1", "27 Nov 2026, 09.40", False, "26 Nov 2026, 15.05", "r"),
        ("25 Nov 2026, 13.30", "Dimas Pratama", "13323110", "Multimeter #1", "26 Nov 2026, 13.30", False, "26 Nov 2026, 08.50", "x"),
        ("24 Nov 2026, 08.10", "Siti Rahmawati", "13322007", "Kunci L set #1", "25 Nov 2026, 08.10", False, "24 Nov 2026, 16.45", "r"),
    ]
    rows = ""
    for b, n, nim, tool, due, late, ret, s in hist:
        due_cls = "num status status--warn" if late else "num"
        rows += (f'<tr><td class="num">{b}</td><td><span>{n}</span><span class="sub num">{nim}</span></td>'
                 f'<td><strong>{tool}</strong></td><td class="{due_cls}">{due}</td><td class="num">{ret}</td>'
                 f'<td>{st[s]}</td></tr>')
    ok = '<span class="status status--brand">Terkirim</span>'
    mails = [
        ("29 Nov 2026, 12.00", "Terlambat", "Dimas Pratama", "13323110@mahasiswa.itb.ac.id", "Tang potong #2", ok),
        ("28 Nov 2026, 12.00", "Batas waktu", "Dimas Pratama", "13323110@mahasiswa.itb.ac.id", "Tang potong #2", ok),
        ("27 Nov 2026, 09.40", "Batas waktu", "Nadia Putri", "13324058@mahasiswa.itb.ac.id", "Solder #1", '<span class="status status--danger">Gagal</span>'),
        ("25 Nov 2026, 14.02", "Manual admin", "Dimas Pratama", "13323110@mahasiswa.itb.ac.id", "Multimeter #1", ok),
    ]
    mrows = "".join(f'<tr><td class="num">{t}</td><td>{k}</td><td><span>{n}</span><span class="sub">{r}</span></td>'
                    f'<td>{tool}</td><td>{res}</td></tr>' for t, k, n, r, tool, res in mails)
    body = body.replace('<tr><td class="empty" colspan="6">Memuat…</td></tr>', rows)
    body = body.replace('<tr><td colspan="5" class="empty">Memuat…</td></tr>', mrows)
    return wrap(body, "Riwayat", "Riwayat")


def keamanan():
    body = page_body("security")
    body = body.replace('class="status" role="status">Memuat…</span>', 'class="status" role="status">Kamera normal</span>')
    body = body.replace('<p id="security-error" class="status status--danger" role="alert" hidden></p>\n', "")
    ev = [
        ("Alarm alat · Multimeter #2", "29/11/2026, 13.58.12", '<a href="#">Lihat foto</a>', "Alarm alat terbuka",
         '<button type="button" class="btn btn--secondary btn--sm">Tandai diperiksa</button>'),
        ("Dugaan tertutup / cahaya kurang", "28/11/2026, 18.40.05", '<a href="#">Lihat foto</a>', "Kamera pulih · 28/11/2026, 18.52.30",
         "<span>Diperiksa · 29/11/2026, 08.05.41</span>"),
        ("Alarm alat · Tang potong #1", "27/11/2026, 10.12.47", '<a href="#">Lihat foto</a>', "Selesai · Pak Indra · 27 Nov 2026, 10.20",
         "<span>Diperiksa · 27/11/2026, 10.21.03</span>"),
    ]
    ev_rows = "".join(f'<tr><td>{a}</td><td class="num">{b}</td><td>{c}</td><td>{d}</td><td>{e}</td></tr>' for a, b, c, d, e in ev)
    del_btn = '<button type="button" class="linkbtn linkbtn--danger">Hapus</button>'
    faces = f'<tr><td><strong>Pak Indra</strong></td><td class="num">5</td><td class="num">12 Nov 2026, 09.30</td><td class="actions">{del_btn}</td></tr>'
    okb = '<span class="status status--brand">Berhasil</span>'
    logins = [
        ("29 Nov 2026, 14.20", "Wajah", okb, "Pak Indra", '<a href="#">Lihat foto</a>'),
        ("29 Nov 2026, 08.02", "PIN", '<span class="status status--danger">Gagal · PIN salah</span>', "—", '<span class="muted">—</span>'),
        ("28 Nov 2026, 16.45", "Wajah", '<span class="status status--danger">Gagal · wajah tidak dikenali</span>', "—", '<a href="#">Lihat foto</a>'),
        ("28 Nov 2026, 16.44", "PIN", okb, "Pak Indra", '<span class="muted">—</span>'),
    ]
    lg_rows = "".join(f'<tr><td class="num">{a}</td><td>{b}</td><td>{c}</td><td>{d}</td><td>{e}</td></tr>' for a, b, c, d, e in logins)
    body = body.replace('<tr><td colspan="5" class="empty">Memuat…</td></tr></tbody></table>\n</section>\n\n<section class="section" aria-labelledby="faces-title"',
                        ev_rows + '</tbody></table>\n</section>\n\n<section class="section" aria-labelledby="faces-title"', 1)
    body = body.replace('<tr><td colspan="4" class="empty">Memuat…</td></tr>', faces)
    body = body.replace('<tr><td colspan="5" class="empty">Memuat…</td></tr>', lg_rows)
    body = body.replace('id="faces-count"></span>', 'id="faces-count">1 admin</span>')
    # Kiosk: camera present, so the enrol form shows and the remote note and live panel stay hidden.
    body = body.replace('id="enrol-form" autocomplete="off" hidden>', 'id="enrol-form" autocomplete="off">')
    body = re.sub(r'<p class="field__hint" id="enrol-remote" hidden>.*?</p>\s*', "", body)
    body = re.sub(r'<div class="face-login__live face-enrol" id="enrol-live" hidden>.*?</div>\s*</div>\s*', "", body, flags=re.S)
    return wrap(body, "Keamanan", "Keamanan")


def tambah():
    body = page_body("input_tool").replace('href="/admin"', 'href="#"')
    body = body.replace('<option value="">Memuat…</option>',
                        '<option value="">Pilih jenis alat</option><option>Jangka sorong</option><option>Kunci L set</option>'
                        '<option>Multimeter</option><option selected="selected">Obeng plus</option><option>Solder</option><option>Tang potong</option>')
    body = body.replace('inputmode="numeric" required>', 'inputmode="numeric" required value="4">')
    body = body.replace('id="unit-preview" aria-live="polite"></span>', 'id="unit-preview" aria-live="polite">Nama unit: Obeng plus #4</span>')
    epcs = ""
    for epc, sel in (("E28068940000501234AB0044", True), ("E28068940000501234AB0045", False)):
        g = re.sub(r"(.{4})(?=.)", r"\1 ", epc)
        on, chk = (" is-selected", ' checked="checked"') if sel else ("", "")
        epcs += (f'<label class="epc-option{on}"><input type="radio" name="epc" value="{epc}"{chk}>'
                 f'<span class="epc-option__epc num">{g}</span></label>')
    body = body.replace('<p class="empty">Belum ada tag baru yang terbaca.</p>', epcs)
    body = body.replace('id="photo-type-name"></span>', 'id="photo-type-name">Obeng plus</span>')
    body = body.replace('<div class="tool-photo tool-photo--lg" id="photo-current"></div>',
                        '<div class="tool-photo tool-photo--lg" id="photo-current"><span class="tool-photo__initials" aria-hidden="true">OP</span></div>')
    body = body.replace('<span class="camera-panel__label" id="photo-cam-label">Menyambungkan kamera…</span>',
                        '<span class="camera-panel__label" id="photo-cam-label">Kamera rak peminjaman</span>')
    body = body.replace('id="units-count"></span>', 'id="units-count">3 unit</span>')
    units = ""
    for no, epc, kind, label in (("1", "0041", "present", "Di rak"), ("2", "0042", "present", "Di rak"), ("3", "0043", "present", "Di rak")):
        g = re.sub(r"(.{4})(?=.)", r"\1 ", "E28068940000501234AB" + epc)
        units += (f'<tr><td>#{no}</td><td class="num epc-cell">{g}</td><td><span class="legend__item">'
                  f'<span class="unit-mark unit-mark--{kind}" aria-hidden="true"></span>{label}</span></td></tr>')
    body = body.replace('<tbody id="units-body"></tbody>', f'<tbody id="units-body">{units}</tbody>')
    return wrap(body, "Tambah alat", "Tambah alat")


def uhf():
    body = page_body("uhf")
    body = body.replace('<p id="rec-error" class="status status--danger" role="alert" hidden></p>\n', "")
    body = body.replace('id="rack-width" type="number"', 'id="rack-width" type="number" value="60"')
    body = body.replace('id="row-gap" type="number"', 'id="row-gap" type="number" value="10"')
    # (name, epc tail, in rack, row, x, seen A, seen B, age)
    tools = [
        ("Jangka sorong #1", "0011", False, 1, 0.20, "0", "0", "belum pernah"),
        ("Tang potong #2", "0022", False, 1, 0.55, "0", "0", "belum pernah"),
        ("Multimeter #1", "0031", True, 2, 0.15, "1.204", "312", "0,4 s"),
        ("Multimeter #2", "0032", True, 2, 0.60, "0", "0", "belum pernah"),
        ("Obeng plus #1", "0041", True, 3, 0.25, "988", "1.150", "0,2 s"),
        ("Obeng plus #3", "0043", True, 3, 0.70, "1.020", "1.098", "0,3 s"),
        ("Solder #1", "0051", True, 4, 0.30, "245", "1.310", "0,6 s"),
        ("Kunci L set #1", "0061", True, 4, 0.75, "190", "1.276", "0,5 s"),
    ]
    dec = lambda v: f"{v:.2f}".replace(".", ",")
    rows = ""
    for r in (1, 2, 3, 4):
        chips = "".join(f'<button type="button" class="rack__chip" style="left: {x * 100:.0f}%;" aria-label="{n}, posisi {dec(x)}">{n} <span>{dec(x)}</span></button>'
                        for n, _, on, row, x, *_ in tools if on and row == r)
        rows += (f'<div class="rack__row"><div class="rack__label"><strong>Baris {r}</strong><span>{r * 10} cm ke reader atas</span>'
                 f'<span>{(5 - r) * 10} cm ke reader bawah</span></div><div class="rack__shelf">{chips}</div></div>')
    body = body.replace('<div id="rack-rows"></div>', f'<div id="rack-rows">{rows}</div>')
    trs = ""
    for n, epc, on, row, x, a, b, age in tools:
        pick = "".join(f'<button type="button" role="radio" aria-checked="{"true" if k == row else "false"}">{k}</button>' for k in (1, 2, 3, 4))
        chk = ' checked="checked"' if on else ""
        trs += (f'<tr><td><input type="checkbox" aria-label="Di rak: {n}"{chk}></td><td><strong>{n}</strong></td>'
                f'<td><div class="rows-pick" role="radiogroup" aria-label="Baris untuk {n}">{pick}</div></td>'
                f'<td class="num">{dec(x) if on else "–"}</td><td><code>E28068940000501234AB{epc}</code></td>'
                f'<td class="num">{a}</td><td class="num">{b}</td><td class="num">{age}</td></tr>')
    body = body.replace('<tbody id="tools-body"><tr><td colspan="8" class="empty">Memuat…</td></tr>', '<tbody id="tools-body">' + trs)
    body = body.replace('id="rec-meta"></span>', 'id="rec-meta">6 alat di rak</span>')
    sess = [
        ("uhf_20261128_101502.jsonl", "rak penuh, tanpa orang", "28 Nov 10.15", "00:30:00", "36.412", "18,4 MB", "Stop"),
        ("uhf_20261127_143010.jsonl", "orang di depan rak bawah", "27 Nov 14.30", "00:12:41", "15.380", "7,6 MB", "Stop"),
        ("uhf_20261126_090005.jsonl", "—", "26 Nov 09.00", "00:04:12", "5.090", "2,5 MB", "terhenti (restart)"),
    ]
    srows = "".join(f'<tr><td>{f}</td><td>{l}</td><td>{w}</td><td class="num">{d}</td><td class="num">{ln}</td>'
                    f'<td class="num">{sz}</td><td>{why}</td><td><a href="#" download="{f}">Unduh</a></td></tr>'
                    for f, l, w, d, ln, sz, why in sess)
    body = body.replace('<tbody id="sessions-body"><tr><td colspan="8" class="empty">Memuat…</td></tr>', '<tbody id="sessions-body">' + srows)
    return wrap(body, "Perekaman UHF", "Perekaman UHF")


if __name__ == "__main__":
    name, fn = sys.argv[1], globals()[sys.argv[2]]
    out = fn()
    assert "Memuat…" not in out, "unfilled table"
    open(f"{S}/c/project/{name}.dc.html", "w").write(out)
