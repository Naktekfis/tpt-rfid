#!/bin/bash
# Read-only export of the data scripts/presence_backtest.py needs, copied back here.
#
#   scripts/jetson_export_flaky.sh <local-dir>
#
# Nothing on the device is changed: the database opens with mode=ro (via the app's Python) and student_id
# is never selected. Files are staged in a fresh temp dir on the Jetson, then removed.
set -euo pipefail

OUT="${1:-}"
HOST="${JETSON_HOST:-tpt-jetson}"
APP_DIR="${JETSON_APP_DIR:-tpt-rfid}"
[ -n "$OUT" ] || { echo "usage: $0 <local-dir>" >&2; exit 1; }
mkdir -p "$OUT"

ssh "$HOST" "bash -s" "$APP_DIR" <<'REMOTE' | tar -C "$OUT" -xf -
set -euo pipefail
case "$1" in /*) APP="$1" ;; *) APP="$HOME/$1" ;; esac
STAGE="$(mktemp -d)"
# no sqlite3 CLI on the Jetson: use the app's Python
PY="$APP/venv/bin/python"; [ -x "$PY" ] || PY="$APP/.venv/bin/python"; [ -x "$PY" ] || PY=python3
"$PY" - "$APP/instance/tpt_rfid.db" "$STAGE" <<'PYEOF'
import csv, sqlite3, sys
db = sqlite3.connect("file:%s?mode=ro" % sys.argv[1], uri=True)
for name, sql in (
    ("alarm_events", "SELECT id, tool_id, started_at, ended_at, ended_by FROM alarm_events ORDER BY id"),
    ("tools", "SELECT id, name, unit_no, status FROM tools ORDER BY id"),
):
    cur = db.execute(sql)
    with open("%s/%s.csv" % (sys.argv[2], name), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([d[0] for d in cur.description])
        w.writerows(cur)
PYEOF
cp "$APP/instance/rack_gate.jsonl" "$STAGE/" 2>/dev/null || : > "$STAGE/rack_gate.jsonl"
journalctl --since today -o short-iso --no-pager 2>/dev/null \
  | grep -E "Rack gate|Presence:|RMT01|Started|ALARM" > "$STAGE/journal.txt" || true
tar -C "$STAGE" -cf - .
rm -rf "$STAGE"
REMOTE
