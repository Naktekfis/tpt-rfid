#!/bin/bash
# Switch the Jetson between two pushed presence-algorithm branches for an A/B
# comparison, e.g.  scripts/jetson_switch.sh presence-lama | presence-baru
# Lighter than deploy_jetson.sh (no staging tests or backup): only for branches
# whose commits were already deployed once. The device's `git reflog` keeps when
# each switch happened, to split the alarm log per algorithm afterwards.
set -euo pipefail
BRANCH="${1:?usage: $0 presence-lama|presence-baru}"
HOST="${JETSON_HOST:-tpt-jetson}"
ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST" "set -e
cd tpt-rfid
PREV=\$(git symbolic-ref -q --short HEAD || git rev-parse HEAD)
git fetch -q origin '$BRANCH'
git checkout -q -f -B '$BRANCH' 'origin/$BRANCH'
# TERM the worker (not HUP): two overlapping workers fight over the PN532.
swap() { kill -TERM \$(pgrep -P \$(systemctl show -p MainPID --value tpt-rfid)); sleep 3; }
# /healthz, or the old status route when the deployed app has no /healthz (404).
healthy() {
    code=\$(curl -sS -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:5000/healthz 2>/dev/null || true)
    if [ \"\$code\" = 404 ]; then curl -fsS -o /dev/null --max-time 5 http://127.0.0.1:5000/api/devices/status; return; fi
    case \"\$code\" in 2*) return 0;; *) return 1;; esac
}
wait_healthy() { for _ in \$(seq 1 30); do sleep 2; healthy && return 0; done; return 1; }
swap
wait_healthy && { echo \"now on $BRANCH (\$(git log --oneline -1))\"; exit 0; }
echo 'no healthy response after switch: going back to '\$PREV
git checkout -q -f \$PREV
swap
wait_healthy || echo 'previous ref is not healthy either'
exit 1"
