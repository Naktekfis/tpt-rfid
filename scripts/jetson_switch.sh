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
git fetch -q origin '$BRANCH'
git checkout -q -f -B '$BRANCH' 'origin/$BRANCH'
# TERM the worker (not HUP): two overlapping workers fight over the PN532.
kill -TERM \$(pgrep -P \$(systemctl show -p MainPID --value tpt-rfid))
sleep 3
for _ in \$(seq 1 30); do
    sleep 2
    curl -fsS -o /dev/null --max-time 5 http://127.0.0.1:5000/api/devices/status \
        && { echo \"now on $BRANCH (\$(git log --oneline -1))\"; exit 0; }
done
echo 'no healthy response after switch'; exit 1"
