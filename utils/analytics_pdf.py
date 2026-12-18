"""Analitik as one A4 PDF (reportlab): page 1 Alat, page 2 Alat lanjutan, page 3 Peminjam.

Takes the dict from utils.analytics.report(). Look follows the canvas boards A4Laporan1-3:
sizes there are CSS px at 96 dpi, here 1 px = 0.75 pt.
"""

from __future__ import annotations

import io
import os
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = colors.HexColor("#0b2a2e")
TEXT = colors.HexColor("#15191e")
MUTED = colors.HexColor("#5b6168")
BRAND = colors.HexColor("#0a464e")
ACCENT = colors.HexColor("#eeb23a")
WARN = colors.HexColor("#a86a00")
TAG = colors.HexColor("#8a5a00")
CREAM = colors.HexColor("#f7f2e2")
TRACK = colors.HexColor("#f1ecdc")
LINE = colors.HexColor("#d8d2c0")
ROW = colors.HexColor("#e8e3d4")
KEYLINE = colors.HexColor("#e6dcbf")
HEAT = [
    CREAM,
    colors.HexColor("#d9d0b0"),
    colors.HexColor("#8fb0b0"),
    colors.HexColor("#3c6f75"),
    BRAND,
]

MONTHS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "Mei",
    "Jun",
    "Jul",
    "Agu",
    "Sep",
    "Okt",
    "Nov",
    "Des",
]
DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat"]
NB = "\u00a0"
PAGE_W, PAGE_H = A4
MX, MY = 18 * mm, 15 * mm
HEAD_H = 46  # first-page header block, pt
BODY_W = PAGE_W - 2 * MX
PAD = 6  # platypus Frame's default padding; margins are reduced by it so the body is BODY_W wide

ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static"
)
LOGO = os.path.join(ROOT, "assets", "orbit.png")
ITB = os.path.join(ROOT, "assets", "Logo_Institut_Teknologi_Bandung.png")
TF = os.path.join(ROOT, "assets", "Logo_Teknik_Fisika_wide.jpg")

_fonts = False


def _register_fonts():
    global _fonts
    if _fonts:
        return
    for name, file in (
        ("Poppins", "Regular"),
        ("Poppins-SemiBold", "SemiBold"),
        ("Poppins-Bold", "Bold"),
    ):
        pdfmetrics.registerFont(
            TTFont(name, os.path.join(ROOT, "fonts", "Poppins-%s.ttf" % file))
        )
    pdfmetrics.registerFontFamily(
        "Poppins",
        normal="Poppins",
        bold="Poppins-Bold",
        italic="Poppins",
        boldItalic="Poppins-Bold",
    )
    _fonts = True


def px(v):
    return v * 0.75


def _style(size, color=TEXT, font="Poppins", leading=1.4, **kw):
    return ParagraphStyle(
        "s",
        fontName=font,
        fontSize=px(size),
        leading=px(size) * leading,
        textColor=color,
        **kw,
    )


# ---------- formatting (same as static/js/admin_analytics.js) ----------
def day(iso, year=False):
    y, m, d = iso[:10].split("-")
    return "%d %s%s" % (int(d), MONTHS[int(m) - 1], " " + y if year else "")


def dur(sec):
    if sec is None:
        return "-"
    m = round(sec / 60)
    d, hh, mm_ = m // 1440, (m % 1440) // 60, m % 60
    if d:
        return "%d%shari%s%d%sj" % (d, NB, NB, hh, NB)
    return "%d%sj%s%02d%sm" % (hh, NB, NB, mm_, NB)


def hour(h):
    return "%02d.00" % h


def pct(a, b):
    return round(a / b * 100) if b else 0


def range_text(period):
    return (
        day(period["start"], period["start"][:4] != period["end"][:4])
        + " - "
        + day(period["end"], True)
    )


def delta(cur, prev, unit=""):
    if prev is None or cur is None:
        return ""
    if unit == "poin":
        diff = cur - prev
    elif prev == 0:
        return ""
    else:
        diff = round((cur - prev) / prev * 100)
    if not diff:
        return "sama dengan periode lalu"
    return "%s%d%s dari periode lalu" % (
        "+" if diff > 0 else "-",
        abs(diff),
        " poin" if unit == "poin" else "%",
    )


def _esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------- pieces ----------
class Bar(Flowable):
    def __init__(self, p, warn=False, height=5.25):
        super().__init__()
        self.p, self.warn, self.h = max(0, min(100, p)), warn, height

    def wrap(self, aw, ah):
        self.w = aw
        return aw, self.h

    def draw(self):
        c = self.canv
        c.setFillColor(TRACK)
        c.rect(0, 0, self.w, self.h, stroke=0, fill=1)
        if self.p:
            c.setFillColor(ACCENT if self.warn else BRAND)
            c.rect(0, 0, self.w * self.p / 100, self.h, stroke=0, fill=1)


class Trend(Flowable):
    """Weekly bars with the count above and the week below; the last week darkest."""

    def __init__(self, weeks, height=112.5):
        super().__init__()
        self.weeks, self.h = weeks, height

    def wrap(self, aw, ah):
        self.w = aw
        return aw, self.h + px(18)

    def draw(self):
        c, n = self.canv, len(self.weeks)
        base = px(18)
        top = max([1] + [w["loans"] for w in self.weeks])
        gap = px(10)
        slot = (self.w - gap * (n - 1)) / n
        bw = min(slot, px(44))
        c.setStrokeColor(INK)
        c.setLineWidth(0.75)
        c.line(0, base, self.w, base)
        for i, w in enumerate(self.weeks):
            x = i * (slot + gap) + (slot - bw) / 2
            bh = (self.h - px(16)) * w["loans"] / top
            c.setFillColor(BRAND if i == n - 1 else HEAT[3])
            c.rect(x, base, bw, bh, stroke=0, fill=1)
            c.setFillColor(TEXT)
            c.setFont("Poppins-SemiBold", px(9.5))
            c.drawCentredString(x + bw / 2, base + bh + px(3), str(w["loans"]))
            c.setFillColor(MUTED)
            c.setFont("Poppins", px(9))
            c.drawCentredString(x + bw / 2, base - px(13), day(w["week"]))


def section_head(title, meta=""):
    t = Table(
        [
            [
                Paragraph(_esc(title), _style(12.5, INK, "Poppins-Bold")),
                Paragraph(_esc(meta), _style(9.5, MUTED, alignment=2)),
            ]
        ],
        colWidths=[BODY_W * 0.6, BODY_W * 0.4],
    )
    t.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, 0), 0.75, INK),
                ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), px(3)),
            ]
        )
    )
    t.spaceBefore, t.spaceAfter = px(14), px(6)
    return t


def kpis(items):
    """items: (number, label, sub, warn)"""
    cells = [
        [
            [
                Paragraph(
                    _esc(n), _style(18, WARN if warn else INK, "Poppins-Bold", 1.15)
                ),
                Paragraph(_esc(label), _style(10)),
                Paragraph(_esc(sub), _style(9, MUTED)),
            ]
            for n, label, sub, warn in items
        ]
    ]
    gap = px(8)
    w = (BODY_W - gap * 3) / 4
    t = Table(
        [[cells[0][0], "", cells[0][1], "", cells[0][2], "", cells[0][3]]],
        colWidths=[w, gap, w, gap, w, gap, w],
    )
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), px(10)),
        ("RIGHTPADDING", (0, 0), (-1, -1), px(6)),
        ("TOPPADDING", (0, 0), (-1, -1), px(8)),
        ("BOTTOMPADDING", (0, 0), (-1, -1), px(8)),
    ]
    for i in (0, 2, 4, 6):
        style.append(("BOX", (i, 0), (i, 0), 0.75, LINE))
    t.setStyle(TableStyle(style))
    t.spaceAfter = px(14)
    return t


def table(head, rows, widths, right=(), bar_cols=(), zebra=True):
    """head/rows of strings or flowables; `right` = right-aligned column indexes."""
    hs = _style(9, MUTED, "Poppins-SemiBold")
    data = (
        [
            [
                Paragraph(
                    _esc(h),
                    ParagraphStyle("h", parent=hs, alignment=2 if i in right else 0),
                )
                for i, h in enumerate(head)
            ]
        ]
        if head
        else []
    )
    data += rows
    t = Table(data, colWidths=[BODY_W * w for w in widths], repeatRows=1 if head else 0)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), px(6)),
        ("TOPPADDING", (0, 0), (-1, -1), px(5)),
        ("BOTTOMPADDING", (0, 0), (-1, -1), px(5)),
        ("LINEBELOW", (0, 1 if head else 0), (-1, -1), 0.5, ROW),
    ]
    if head:
        style.append(("LINEBELOW", (0, 0), (-1, 0), 0.75, LINE))
    for c in bar_cols:
        style.append(("RIGHTPADDING", (c, 0), (c, -1), px(12)))
    t.setStyle(TableStyle(style))
    return t


def cell(text, sub="", right=False, color=TEXT, bold=False):
    s = _style(10.5, color, alignment=2 if right else 0)
    html = "<b>%s</b>" % _esc(text) if bold else _esc(text)
    if sub:
        html += '<br/><font size="%s" color="#5b6168">%s</font>' % (px(9), _esc(sub))
    return Paragraph(html, s)


def name_cell(name, sub=""):
    return cell(name, sub, bold=True)


def rank(rows, warn=False):
    """rows: (name, sub, percent, value)"""
    return table(
        None,
        [[name_cell(n, s), Bar(p, warn), cell(v, right=True)] for n, s, p, v in rows],
        [0.44, 0.36, 0.20],
        bar_cols=(1,),
    )


def rank_half(rows, warn=False):
    w = (BODY_W - px(20)) / 2
    t = Table(
        [[name_cell(n, s), Bar(p, warn), cell(v, right=True)] for n, s, p, v in rows],
        colWidths=[w * 0.44, w * 0.32, w * 0.24],
    )
    t.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), px(6)),
                ("RIGHTPADDING", (1, 0), (1, -1), px(10)),
                ("TOPPADDING", (0, 0), (-1, -1), px(5)),
                ("BOTTOMPADDING", (0, 0), (-1, -1), px(5)),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, ROW),
            ]
        )
    )
    return t


def small(text):
    p = Paragraph(_esc(text), _style(9.5, MUTED))
    p.spaceBefore = px(4)
    return p


def none_note(text="Belum ada data pada periode ini."):
    return small(text)


def note_box(notes):
    rows = [[Paragraph("PERLU PERHATIAN", _style(9.5, INK, "Poppins-Bold")), ""]]
    rows += [
        [
            Paragraph(_esc(n["tag"]).upper(), _style(9, TAG, "Poppins-SemiBold")),
            Paragraph(
                "<b>%s:</b> %s" % (_esc(n["name"]), _esc(n["text"])), _style(10.5)
            ),
        ]
        for n in notes
    ]
    t = Table(rows, colWidths=[px(120), BODY_W - px(120)])
    t.setStyle(
        TableStyle(
            [
                ("SPAN", (0, 0), (1, 0)),
                ("BACKGROUND", (0, 0), (-1, -1), CREAM),
                ("LINEBEFORE", (0, 0), (0, -1), 2.25, ACCENT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, -1), px(12)),
                ("LEFTPADDING", (1, 0), (1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), px(8)),
                ("TOPPADDING", (0, 0), (-1, -1), px(2)),
                ("BOTTOMPADDING", (0, 0), (-1, -1), px(2)),
                ("TOPPADDING", (0, 0), (-1, 0), px(8)),
                ("BOTTOMPADDING", (0, -1), (-1, -1), px(8)),
            ]
        )
    )
    t.spaceAfter = px(4)
    return t


def key_box(items):
    rows = [[Paragraph("KETERANGAN", _style(8.5, MUTED, "Poppins-Bold")), ""]]
    rows += [
        [
            Paragraph(_esc(a), _style(9.5, TEXT, "Poppins-SemiBold")),
            Paragraph(_esc(b), _style(9.5, MUTED)),
        ]
        for a, b in items
    ]
    t = Table(rows, colWidths=[px(92), BODY_W - px(92)])
    t.setStyle(
        TableStyle(
            [
                ("SPAN", (0, 0), (1, 0)),
                ("LINEBEFORE", (0, 0), (0, -1), 1.5, KEYLINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, -1), px(10)),
                ("LEFTPADDING", (1, 0), (1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), px(1)),
            ]
        )
    )
    t.spaceBefore = px(10)
    return t


def heat_grid(heat, open_hour):
    hs = _style(9, MUTED, alignment=1)
    rows = [
        [""] + [Paragraph("%02d" % (open_hour + i), hs) for i in range(len(heat[0]))]
    ]
    rows += [
        [Paragraph(DAYS[d][:3], _style(9, MUTED))] + [""] * len(r)
        for d, r in enumerate(heat)
    ]
    top = max([1] + [v for r in heat for v in r])
    n = len(heat[0])
    t = Table(
        rows,
        colWidths=[px(34)] + [(BODY_W - px(34)) / n] * n,
        rowHeights=[None] + [px(25)] * len(heat),
    )
    style = [
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), px(3)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for d, r in enumerate(heat):
        for i, v in enumerate(r):
            lvl = -(-v * 4 // top) if v else 0  # ceil, as in the page
            style.append(("BACKGROUND", (i + 1, d + 1), (i + 1, d + 1), HEAT[lvl]))
            style.append(
                ("LINEAFTER", (i + 1, d + 1), (i + 1, d + 1), px(3), colors.white)
            )
            style.append(
                ("LINEBELOW", (i + 1, d + 1), (i + 1, d + 1), px(3), colors.white)
            )
    t.setStyle(TableStyle(style))
    return t


def heat_legend():
    ls = _style(9, MUTED)
    cells = [Paragraph("Sepi", ls)] + [""] * 5 + [Paragraph("Ramai", ls)]
    t = Table(
        [cells],
        colWidths=[px(26)] + [px(20)] * 5 + [px(40)],
        rowHeights=[px(14)],
        hAlign="LEFT",
    )
    style = [
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (6, 0), (6, 0), px(4)),
    ]
    for i in range(5):
        style += [
            ("BACKGROUND", (i + 1, 0), (i + 1, 0), HEAT[i]),
            ("LINEAFTER", (i + 1, 0), (i + 1, 0), px(4), colors.white),
            ("LINEABOVE", (i + 1, 0), (i + 1, 0), px(2.5), colors.white),
            ("LINEBELOW", (i + 1, 0), (i + 1, 0), px(2.5), colors.white),
        ]
    t.setStyle(TableStyle(style))
    t.spaceBefore = px(6)
    return t


def page_title(text, sub=""):
    html = _esc(text) + (
        ' <font name="Poppins" size="%s" color="#5b6168">%s</font>'
        % (px(11), _esc(sub))
        if sub
        else ""
    )
    p = Paragraph(html, _style(15, INK, "Poppins-Bold", 1.2))
    p.spaceAfter = px(10)
    return p


# ---------- texts shared with the page ----------
def peak_text(peak):
    if not peak:
        return None
    return "%s %s-%s" % (DAYS[peak["day"]], hour(peak["hour"]), hour(peak["hour"] + 1))


def key_items(period):
    o, c = period["open_hours"]
    return [
        (
            "Pemakaian",
            "berapa persen jam buka lab alat itu sedang di luar rak (dipinjam). Jenis dengan lebih dari 1 unit dihitung rata-rata.",
        ),
        (
            "Habis di rak",
            "semua unit satu jenis sedang dipinjam, jadi tidak ada yang bisa diambil. Angka kedua = total lamanya.",
        ),
        (
            "Jam buka lab",
            "Senin-Jumat %s-%s WIB. Malam dan akhir pekan tidak dihitung."
            % (hour(o), hour(c)),
        ),
    ]


def empty_text(t):
    return (
        "%d kali · %d%sj" % (t["empty"], round(t["empty_seconds"] / 3600), NB)
        if t["empty"]
        else "Tidak pernah"
    )


# ---------- pages ----------
def _alat(a, period):
    k = a["kpi"]
    worst = k["empty_worst"]
    peak = k["peak"]
    story = [
        page_title("Alat"),
        kpis(
            [
                (
                    str(k["loans"]),
                    "Peminjaman",
                    delta(k["loans"], k["loans_prev"]),
                    False,
                ),
                (
                    "%d / %d" % (k["out_now"], k["units"]),
                    "Unit sedang dipinjam",
                    "saat ini",
                    False,
                ),
                (
                    str(k["empty"]),
                    "Kali alat habis di rak",
                    "terbanyak %s (%d kali)" % (worst["name"], worst["empty"])
                    if worst
                    else "",
                    k["empty"] > 0,
                ),
                (
                    "%s %s" % (DAYS[peak["day"]][:3], hour(peak["hour"]))
                    if peak
                    else "-",
                    "Jam paling ramai",
                    peak_text(peak) or "belum ada peminjaman",
                    False,
                ),
            ]
        ),
    ]
    if a["notes"]:
        story.append(note_box(a["notes"]))
    rows = []
    for t in a["types"]:
        if not t["units"]:
            rows.append(
                [
                    name_cell(t["name"], "0 unit"),
                    cell(t["loans"] or "-", right=True),
                    cell("Belum ada unit", color=MUTED),
                    "",
                    "",
                    "",
                    "",
                ]
            )
            continue
        warn = t["empty"] >= 5
        rows.append(
            [
                name_cell(t["name"], "%d unit" % t["units"]),
                cell(t["loans"], right=True),
                Bar(t["usage"], t["usage"] >= 70),
                cell("%d%%" % t["usage"], right=True),
                cell(
                    empty_text(t), right=True, color=WARN if warn else TEXT, bold=warn
                ),
                cell(dur(t["avg_seconds"]), right=True),
                cell(t["late"], right=True),
            ]
        )
    story += [
        section_head("Pemakaian per jenis"),
        table(
            [
                "Jenis",
                "Dipinjam",
                "Pemakaian",
                "",
                "Habis di rak",
                "Rata-rata lama",
                "Terlambat",
            ],
            rows,
            [0.18, 0.1, 0.26, 0.08, 0.16, 0.13, 0.09],
            right=(1, 3, 4, 5, 6),
            bar_cols=(2,),
        ),
        key_box(key_items(period)),
    ]
    return story


def _alat2(a, period):
    open_hour = period["open_hours"][0]
    peak = peak_text(a["kpi"]["peak"])
    max_top = max([1] + [u["loans"] for u in a["top_units"]])
    return [
        page_title("Alat", "lanjutan"),
        section_head("Waktu ramai", "peminjaman per jam, WIB"),
        heat_grid(a["heat"], open_hour),
        heat_legend(),
        small(
            (
                "Paling ramai: %s. " % peak
                if peak
                else "Belum ada peminjaman pada jam buka. "
            )
            + "Makin gelap kotaknya, makin banyak peminjaman dimulai di jam itu."
        ),
        section_head("Tren mingguan", "%d minggu terakhir" % len(a["trend"])),
        Trend(a["trend"]),
        small("Jumlah peminjaman per minggu. Batang paling gelap = minggu terakhir."),
        KeepTogether(
            [
                section_head("Unit paling sering dipinjam", "kali pinjam"),
                rank(
                    [
                        (u["name"], "", pct(u["loans"], max_top), u["loans"])
                        for u in a["top_units"]
                    ]
                )
                if a["top_units"]
                else none_note(),
            ]
        ),
        KeepTogether(
            [
                section_head("Unit paling jarang dipinjam", "kali pinjam"),
                rank(
                    [
                        (
                            u["name"],
                            "terakhir " + day(u["last"])
                            if u["last"]
                            else "tidak dipinjam dalam periode ini",
                            pct(u["loans"], max_top),
                            u["loans"],
                        )
                        for u in a["rare_units"]
                    ]
                )
                if a["rare_units"]
                else none_note(),
            ]
        ),
    ]


def _peminjam(p):
    k = p["kpi"]
    max_top = max([1] + [s["loans"] for s in p["top"]])
    year = lambda nim: "20" + nim[3:5] if nim else "-"  # noqa: E731
    half = (BODY_W - px(20)) / 2

    def head_half(title, meta):
        t = Table(
            [
                [
                    Paragraph(_esc(title), _style(12.5, INK, "Poppins-Bold")),
                    Paragraph(_esc(meta), _style(9.5, MUTED, alignment=2)),
                ]
            ],
            colWidths=[half * 0.55, half * 0.45],
        )
        t.setStyle(
            TableStyle(
                [
                    ("LINEBELOW", (0, 0), (-1, 0), 0.75, INK),
                    ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), px(3)),
                ]
            )
        )
        return t

    left = [
        head_half("Peminjam teraktif", "kali pinjam"),
        Spacer(1, px(6)),
        rank_half(
            [
                (s["name"], s["nim"], pct(s["loans"], max_top), s["loans"])
                for s in p["top"]
            ]
        )
        if p["top"]
        else none_note(),
    ]
    right = [
        head_half("Paling sering terlambat", "terlambat dari total"),
        Spacer(1, px(6)),
        rank_half(
            [
                (
                    s["name"],
                    s["nim"],
                    pct(s["late"], s["loans"]),
                    "%d dari %d" % (s["late"], s["loans"]),
                )
                for s in p["late"]
            ],
            True,
        )
        if p["late"]
        else none_note("Tidak ada yang terlambat pada periode ini."),
    ]
    cols = Table([[left, "", right]], colWidths=[half, px(20), half])
    cols.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )

    years = [
        [
            name_cell(y["year"]),
            Bar(pct(y["active"], y["students"])),
            cell("%d%%" % pct(y["active"], y["students"]), right=True),
            cell("%d dari %d" % (y["active"], y["students"]), right=True),
        ]
        for y in p["years"]
    ]
    longest = [
        [
            name_cell(s["name"], s["nim"]),
            cell(s["tool"]),
            cell(
                dur(s["seconds"]) + (" (belum kembali)" if s["open"] else ""),
                right=True,
            ),
        ]
        for s in p["longest"]
    ]
    new = [
        [
            name_cell(s["name"], s["nim"]),
            cell(year(s["nim"])),
            cell(s["tool"]),
            cell(day(s["at"]), right=True),
        ]
        for s in p["new_list"]
    ]
    dt = delta(k["on_time"], k["on_time_prev"], "poin")
    return [
        page_title("Peminjam"),
        kpis(
            [
                (
                    str(k["active"]),
                    "Peminjam aktif",
                    "dari %d di Daftar NIM" % k["roster"],
                    False,
                ),
                (str(k["new"]), "Peminjam baru", "pertama kali pinjam", False),
                (
                    "-" if k["on_time"] is None else "%d%%" % k["on_time"],
                    "Kembali tepat waktu",
                    dt,
                    False,
                ),
                (
                    dur(k["avg_seconds"]),
                    "Rata-rata lama pinjam",
                    "batas %d hari" % p["loan_days"],
                    False,
                ),
            ]
        ),
        cols,
        section_head(
            "Keaktifan per angkatan", "mahasiswa di Daftar NIM yang pernah meminjam"
        ),
        table(
            ["Angkatan", "Pernah meminjam", "", "Mahasiswa"],
            years,
            [0.2, 0.4, 0.15, 0.25],
            right=(2, 3),
            bar_cols=(1,),
        )
        if years
        else none_note("Daftar NIM masih kosong."),
        section_head("Peminjaman terlama", "batas %d hari" % p["loan_days"]),
        table(["Peminjam", "Alat", "Lama"], longest, [0.4, 0.35, 0.25], right=(2,))
        if longest
        else none_note(),
        section_head("Peminjam baru", "pertama kali pinjam di periode ini"),
        table(
            ["Peminjam", "Angkatan", "Alat pertama", "Tanggal"],
            new,
            [0.36, 0.16, 0.32, 0.16],
            right=(3,),
        )
        if new
        else none_note("Tidak ada peminjam baru pada periode ini."),
    ]


# ---------- page frame ----------
def _numbered(header):
    """Canvas class that writes "Halaman n dari N" once N is known."""

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kw):
            super().__init__(*args, **kw)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                header(self, self._pageNumber, total)
                super().showPage()
            super().save()

    return NumberedCanvas


def _image(c, path, x, y, h):
    from reportlab.lib.utils import ImageReader

    img = ImageReader(path)
    iw, ih = img.getSize()
    w = h * iw / ih
    c.drawImage(img, x, y, w, h, mask="auto")
    return w


def _frame(rng, made):
    def draw(c, n, total):
        top = PAGE_H - MY
        if n == 1:
            _image(c, LOGO, MX, top - px(30) - px(4), px(30))
            c.setFillColor(INK)
            c.setFont("Poppins-Bold", px(18))
            c.drawRightString(PAGE_W - MX, top - px(18), "Laporan Analitik")
            c.setFillColor(MUTED)
            c.setFont("Poppins", px(10))
            c.drawRightString(PAGE_W - MX, top - px(32), rng)
            c.drawRightString(PAGE_W - MX, top - px(45), made)
            line_y, lw = top - HEAD_H - px(4), 1.5
        else:
            _image(c, LOGO, MX, top - px(18), px(18))
            c.setFillColor(MUTED)
            c.setFont("Poppins", px(10))
            c.drawRightString(
                PAGE_W - MX,
                top - px(13),
                "Laporan Analitik · " + rng.split(" · ")[0].replace("Periode ", ""),
            )
            line_y, lw = top - px(24), 0.75
        c.setStrokeColor(INK)
        c.setLineWidth(lw)
        c.line(MX, line_y, PAGE_W - MX, line_y)

        # credit block + page number
        y = MY + px(26)
        c.setFillColor(MUTED)
        c.setFont("Poppins", px(8.5))
        c.drawString(MX, y, "Developed with")
        c.setStrokeColor(LINE)
        c.setLineWidth(0.5)
        c.line(
            MX + c.stringWidth("Developed with", "Poppins", px(8.5)) + px(8),
            y + px(3),
            PAGE_W - MX,
            y + px(3),
        )
        y2 = MY
        x = MX + _image(c, ITB, MX, y2, px(18)) + px(8)
        c.line(x, y2 + px(1), x, y2 + px(17))
        x += px(8)
        x += _image(c, TF, x, y2 + px(2), px(14)) + px(8)
        c.setFillColor(TEXT)
        c.setFont("Poppins-SemiBold", px(8.5))
        c.drawString(x, y2 + px(9), "Lab Fabrikasi")
        c.setFillColor(MUTED)
        c.setFont("Poppins", px(8.5))
        c.drawString(x, y2, "TF ITB")
        c.setFillColor(TEXT)
        c.setFont("Poppins", px(9))
        c.drawRightString(PAGE_W - MX, y2 + px(5), "Halaman %d dari %d" % (n, total))

    return draw


def build(data: dict, made: datetime) -> bytes:
    """`data` = analytics.report(...); `made` = WIB time printed in the header."""
    _register_fonts()
    period = data["period"]
    rng = "Periode " + range_text(period)
    if period["compare"]:
        rng += " · dibanding periode sebelumnya"
    made_text = "Dibuat %s, %s WIB" % (
        day(made.date().isoformat(), True),
        made.strftime("%H.%M"),
    )
    story = _alat(data["alat"], period)
    story.append(PageBreak())
    story += _alat2(data["alat"], period)
    story.append(PageBreak())
    story += _peminjam(data["peminjam"])

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MX - PAD,
        rightMargin=MX - PAD,
        topMargin=MY + HEAD_H + px(14) - PAD,
        bottomMargin=MY + px(44) - PAD,
        title="Laporan Analitik Orbit",
        author="Orbit · Lab Fabrikasi TF ITB",
    )
    doc.build(story, canvasmaker=_numbered(_frame(rng, made_text)))
    return buf.getvalue()

