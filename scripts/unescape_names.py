"""
Undo the old HTML-escaping of names kept in the database ("D&#x27;Angelo" -> "D'Angelo").

  .venv/bin/python scripts/unescape_names.py [--db instance/tpt_rfid.db]           # dry run
  .venv/bin/python scripts/unescape_names.py [--db instance/tpt_rfid.db] --apply   # one transaction

Back up the database first.
"""

from __future__ import annotations

import argparse
import html
import sqlite3

COLUMNS = [
    ("students", "name"),
    ("roster_students", "name"),
    ("tools", "name"),
    ("tool_types", "name"),
    ("transactions", "student_name"),
    ("transactions", "tool_name"),
]


def unescape_db(path: str, apply: bool = False) -> dict:
    """Return {"table.column": [(id, old, new), ...]} for rows html.unescape would change."""
    con = sqlite3.connect(path)
    try:
        found = {}
        for table, col in COLUMNS:
            rows = con.execute(
                f"SELECT rowid, {col} FROM {table} WHERE {col} LIKE '%&%;%'"
            ).fetchall()
            changes = [(i, v, html.unescape(v)) for i, v in rows if html.unescape(v) != v]
            found[f"{table}.{col}"] = changes
            if apply:
                con.executemany(
                    f"UPDATE {table} SET {col} = ? WHERE rowid = ?",
                    [(new, i) for i, _, new in changes],
                )
        con.commit()  # one transaction: sqlite3 opens it on the first UPDATE
        return found
    finally:
        con.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--db", default="instance/tpt_rfid.db")
    ap.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    ap.add_argument("--dry-run", action="store_true", help="only report (the default)")
    args = ap.parse_args()
    found = unescape_db(args.db, apply=args.apply and not args.dry_run)
    for key, changes in found.items():
        print(f"{key}: {len(changes)} row(s)")
        for _, old, new in changes[:5]:
            print(f"    {old!r} -> {new!r}")
    print("applied" if args.apply and not args.dry_run else "dry run, nothing written")


if __name__ == "__main__":
    main()
