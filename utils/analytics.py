"""Analitik (/admin/analytics): tool usage and borrower habits over a WIB date range.

Times are stored in UTC (naive); days, hours and weeks here are WIB.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from flask import current_app

from utils.helpers import WIB_OFFSET
from utils.models import (
    DeletedStudent,
    RosterStudent,
    Student,
    Tool,
    ToolType,
    Transaction,
    db,
)

OPEN_HOUR, CLOSE_HOUR = 7, 18  # lab open hours, WIB, Monday to Friday
WARN_USAGE = 70  # % of open hours out of the rack
WARN_EMPTY = 5  # times no unit of a type was left
WARN_LATE = 2  # late loans of one type, when also at least 20% of its loans
NEVER_NOTES = 3  # never-borrowed units named one by one in "Perlu perhatian"
TOP_N = 5
TREND_WEEKS = 8


def angkatan(nim: str) -> str:
    """Intake year from a NIM: 13323018 -> "2023"."""
    return "20" + nim[3:5]


def _wib(dt: datetime) -> datetime:
    return dt + WIB_OFFSET


def _utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day) - WIB_OFFSET


def _iso(dt):
    return _wib(dt).strftime("%Y-%m-%dT%H:%M") if dt else None


def open_seconds(a: datetime, b: datetime) -> float:
    """Seconds of the UTC interval [a, b) inside the lab's open hours."""
    a, b = _wib(a), _wib(b)
    total = 0.0
    day = datetime(a.year, a.month, a.day)
    while day < b:
        if day.weekday() < 5:
            lo = max(a, day + timedelta(hours=OPEN_HOUR))
            hi = min(b, day + timedelta(hours=CLOSE_HOUR))
            if hi > lo:
                total += (hi - lo).total_seconds()
        day += timedelta(days=1)
    return total


def empty_stats(loans, units: int, s: datetime, e: datetime, now: datetime):
    """(times every one of `units` units was out, starting in [s, e);
    open-hour seconds inside [s, min(e, now)) during which every unit was out)."""
    if units <= 0:
        return 0, 0
    events = []
    for t in loans:
        events.append((t.borrow_time, 1))
        events.append((t.return_time or now, -1))
    events.sort()  # at equal times a return (-1) comes before a borrow
    stop = min(e, now)
    out = count = 0
    seconds = 0.0
    since = None
    for at, step in events:
        out += step
        if step == 1 and out == units:
            since = at
            count += s <= at < e
        elif step == -1 and out == units - 1 and since is not None:
            seconds += open_seconds(max(since, s), min(at, stop))
            since = None
    if since is not None:
        seconds += open_seconds(max(since, s), stop)
    return count, round(seconds)


def _late(t, now) -> bool:
    return (t.return_time or now) > t.effective_due_at


def on_time_pct(loans, now):
    """% returned by the due time, of loans that are returned or already overdue."""
    settled = [t for t in loans if t.return_time or _late(t, now)]
    if not settled:
        return None
    ok = sum(1 for t in settled if t.return_time and not _late(t, now))
    return round(100 * ok / len(settled))


def _seconds(t, now) -> float:
    return ((t.return_time or now) - t.borrow_time).total_seconds()


def _avg_seconds(loans):
    done = [
        (t.return_time - t.borrow_time).total_seconds() for t in loans if t.return_time
    ]
    return round(sum(done) / len(done)) if done else None


def report(start, end: date, now: datetime | None = None) -> dict:
    """Both tabs for WIB days start..end (inclusive); start None = since the first loan.
    shortcut: loads every transaction; fine for a lab's few thousand rows, move the
    filters into SQL if it grows to hundreds of thousands."""
    now = now or datetime.utcnow()
    loans = Transaction.query.order_by(Transaction.borrow_time).all()
    since_first = start is None
    if since_first:
        start = _wib(loans[0].borrow_time).date() if loans else end
    s, e = _utc(start), _utc(end + timedelta(days=1))
    ps = s - (e - s)
    cur = [t for t in loans if s <= t.borrow_time < e]
    prev = None if since_first else [t for t in loans if ps <= t.borrow_time < s]

    return {
        "period": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "compare": not since_first,
            "open_hours": [OPEN_HOUR, CLOSE_HOUR],
        },
        "alat": _tools_tab(loans, cur, prev, s, e, now),
        "peminjam": _borrowers_tab(loans, cur, prev, now, s, e),
    }


def _tools_tab(loans, cur, prev, s, e, now):
    tools = db.session.query(Tool.id, Tool.name, Tool.type_id, Tool.status).all()
    active = [t for t in tools if t.status != "deleted"]
    type_of = {t.id: t.type_id for t in tools}
    units = Counter(t.type_id for t in active)
    by_type = defaultdict(list)
    active_ids = {t.id for t in active}
    for t in loans:
        if t.tool_id in active_ids:  # units counts active ones only
            by_type[type_of.get(t.tool_id)].append(t)

    stop = min(e, now)
    open_total = open_seconds(s, stop)
    types = []
    for type_id, name in db.session.query(ToolType.id, ToolType.name):
        n, mine = units[type_id], by_type[type_id]
        kept = [t for t in mine if s <= t.borrow_time < e]
        empty, empty_secs = empty_stats(mine, n, s, e, now)
        used = sum(
            open_seconds(max(t.borrow_time, s), min(t.return_time or now, stop))
            for t in mine
        )
        types.append(
            {
                "name": name,
                "units": n,
                "loans": len(kept),
                "usage": min(100, round(100 * used / (n * open_total)))
                if n and open_total
                else 0,
                "empty": empty,
                "empty_seconds": empty_secs,
                "avg_seconds": _avg_seconds(kept),
                "late": sum(1 for t in kept if _late(t, now)),
            }
        )
    types.sort(key=lambda r: (r["units"] == 0, -r["usage"], -r["loans"], r["name"]))

    heat = [[0] * (CLOSE_HOUR - OPEN_HOUR) for _ in range(5)]
    for t in cur:
        w = _wib(t.borrow_time)
        if w.weekday() < 5 and OPEN_HOUR <= w.hour < CLOSE_HOUR:
            heat[w.weekday()][w.hour - OPEN_HOUR] += 1

    last_day = _wib(e - timedelta(seconds=1)).date()
    monday = last_day - timedelta(days=last_day.weekday())
    weeks = [monday - timedelta(weeks=i) for i in range(TREND_WEEKS - 1, -1, -1)]
    per_week = Counter()
    for t in loans:
        d = _wib(t.borrow_time).date()
        per_week[d - timedelta(days=d.weekday())] += 1

    count = Counter(t.tool_id for t in cur)
    last = {
        t.tool_id: t.borrow_time for t in loans
    }  # loans are sorted: the latest wins
    ranked = [
        {"name": t.name, "loans": count[t.id], "last": _iso(last.get(t.id)), "id": t.id}
        for t in active
    ]
    top = sorted(
        (u for u in ranked if u["loans"]), key=lambda u: (-u["loans"], u["name"])
    )[:TOP_N]
    top_ids = {u["id"] for u in top}
    rare = sorted(
        (u for u in ranked if u["id"] not in top_ids),
        key=lambda u: (u["loans"], u["last"] or "", u["name"]),
    )[:3]

    peak = None
    for d, row in enumerate(heat):
        for i, v in enumerate(row):
            if v and (peak is None or v > peak[0]):
                peak = (v, d, OPEN_HOUR + i)

    never = [u for u in ranked if not u["loans"]]
    best = {}  # type id -> most borrowed unit of that type in the period
    for t in active:
        b = best.get(t.type_id)
        if b is None or count[t.id] > count[b.id]:
            best[t.type_id] = t

    notes = []
    for r in types:
        if r["units"] and (r["usage"] >= WARN_USAGE or r["empty"] >= WARN_EMPTY):
            notes.append(_note(
                "Sering habis", r["name"],
                "semua unit sedang dipinjam %d kali dalam periode ini, total %d jam (%d%% dari jam buka lab). "
                "Pertimbangkan menambah unit."
                % (r["empty"], round(r["empty_seconds"] / 3600),
                   round(100 * r["empty_seconds"] / open_total) if open_total else 0)))
    for r in types:
        if r["late"] >= WARN_LATE and 5 * r["late"] >= r["loans"]:
            notes.append(_note(
                "Sering terlambat", r["name"],
                "%d dari %d peminjaman dikembalikan lewat dari batas %d hari."
                % (r["late"], r["loans"], current_app.config.get("LOAN_DAYS", 1))))
    if len(never) > NEVER_NOTES:
        notes.append(_note(
            "Tidak pernah dipinjam", "%d unit" % len(never),
            "tidak dipinjam sama sekali dalam periode ini: %s."
            % ", ".join(u["name"] for u in sorted(never, key=lambda u: u["name"]))))
    else:
        for u in never:
            other = best.get(type_of[u["id"]])
            text = "tidak dipinjam sama sekali dalam periode ini"
            if other is not None and count[other.id]:
                text += ", sementara %s dipinjam %d kali" % (other.name, count[other.id])
            notes.append(_note("Tidak pernah dipinjam", u["name"], text + "."))
    for r in types:
        if r["units"] == 0:
            notes.append(_note(
                "Belum ada unit", r["name"],
                "jenis ini sudah terdaftar tetapi belum punya unit, jadi belum bisa dipinjam."))

    active_ids = {t.id for t in active}
    worst = max(types, key=lambda r: r["empty"], default=None)
    return {
        "kpi": {
            "loans": len(cur),
            "loans_prev": None if prev is None else len(prev),
            "out_now": len(
                {t.tool_id for t in loans if t.return_time is None} & active_ids
            ),
            "units": len(active),
            "empty": sum(r["empty"] for r in types),
            "empty_worst": {"name": worst["name"], "empty": worst["empty"]}
            if worst and worst["empty"]
            else None,
            "peak": {"day": peak[1], "hour": peak[2]} if peak else None,
        },
        "notes": notes,
        "types": types,
        "heat": heat,
        "trend": [{"week": w.isoformat(), "loans": per_week[w]} for w in weeks],
        "top_units": top,
        "rare_units": rare,
        "never_units": [u["name"] for u in never],
    }


def _note(tag, name, text):
    return {"tag": tag, "name": name, "text": text}


def _borrowers_tab(loans, cur, prev, now, s, e):
    students = {
        r.id: r for r in db.session.query(Student.id, Student.name, Student.nim)
    }
    deleted = {sid for (sid,) in db.session.query(DeletedStudent.student_id)}
    roster = [nim for (nim,) in db.session.query(RosterStudent.nim)]

    def who(sid, fallback=""):
        st = students.get(sid)
        return {"name": st.name if st else fallback, "nim": st.nim if st else ""}

    first = {}
    for t in loans:
        first.setdefault(t.student_id, t)
    new = [t for t in first.values() if s <= t.borrow_time < e]

    count = Counter(t.student_id for t in cur)
    late = Counter(t.student_id for t in cur if _late(t, now))
    listed = [sid for sid in count if sid not in deleted]

    active_nims = {students[sid].nim for sid in listed if sid in students}
    by_year = defaultdict(lambda: [0, 0])
    for nim in roster:
        row = by_year[angkatan(nim)]
        row[0] += 1
        row[1] += nim in active_nims

    longest = sorted(
        (t for t in cur if t.student_id not in deleted), key=lambda t: -_seconds(t, now)
    )[:3]
    return {
        "kpi": {
            "active": len(listed),
            "roster": len(roster),
            "new": len(new),
            "on_time": on_time_pct(cur, now),
            "on_time_prev": None if prev is None else on_time_pct(prev, now),
            "avg_seconds": _avg_seconds(cur),
        },
        "top": [
            dict(who(sid), loans=count[sid])
            for sid in sorted(listed, key=lambda i: (-count[i], who(i)["name"]))[:TOP_N]
        ],
        "late": [
            dict(who(sid), late=late[sid], loans=count[sid])
            for sid in sorted(
                (i for i in listed if late[i]),
                key=lambda i: (-late[i], -late[i] / count[i], who(i)["name"]),
            )[:TOP_N]
        ],
        "years": [
            {"year": y, "students": v[0], "active": v[1]}
            for y, v in sorted(by_year.items(), reverse=True)
        ],
        "longest": [
            dict(
                who(t.student_id, t.student_name),
                tool=t.tool_name,
                seconds=_seconds(t, now),
                open=t.return_time is None,
            )
            for t in longest
        ],
        "new_list": [
            dict(
                who(t.student_id, t.student_name),
                tool=t.tool_name,
                at=_iso(t.borrow_time),
            )
            for t in sorted(new, key=lambda t: t.borrow_time, reverse=True)
            if t.student_id not in deleted
        ],
        "loan_days": current_app.config.get("LOAN_DAYS", 1),
    }
