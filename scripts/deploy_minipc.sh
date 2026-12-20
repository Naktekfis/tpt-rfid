#!/bin/bash
# Deploy a pushed release tag to the mini PC station (Docker).
#
#   scripts/deploy_minipc.sh <tag>      e.g. v2026.12.21
#
# Needs the image ghcr.io/naktekfis/tpt-rfid:<tag> (built by
# .github/workflows/docker-image.yml when the tag is pushed). On the mini PC:
# pull the image, back up the DB, swap compose.yaml + TAG, restart the app (stop,
# then start: never two readers on one port), wait for healthy, and on failure put
# the previous compose.yaml + TAG back. Like deploy_jetson.sh, it never pushes.
set -euo pipefail

TAG="${1:-}"
HOST="${MINIPC_HOST:-minipc}"
APP_DIR="${MINIPC_APP_DIR:-tpt-rfid}"
IMAGE="${MINIPC_IMAGE:-ghcr.io/naktekfis/tpt-rfid}"

die() { printf 'deploy_minipc.sh: %s\n' "$*" >&2; exit 1; }

[[ "$TAG" =~ ^v[0-9]{4}\.[0-9]{2}\.[0-9]{2}(\.[0-9]+)?$ ]] || die "usage: $0 vYYYY.MM.DD[.N]"
cd "$(dirname "$0")/.."

LOCAL="$(git rev-parse --verify -q "refs/tags/$TAG^{commit}")" || die "no local tag $TAG"
REMOTE="$(git ls-remote origin "refs/tags/$TAG^{}" | cut -f1)"
[ -n "$REMOTE" ] || REMOTE="$(git ls-remote origin "refs/tags/$TAG" | cut -f1)"
[ "$REMOTE" = "$LOCAL" ] || die "tag $TAG not pushed or differs on origin (git push origin $TAG)"
git fetch -q origin main
git merge-base --is-ancestor "$LOCAL" origin/main || die "$TAG is not on origin/main (push main first)"
git show "$LOCAL:compose.yaml" > /dev/null 2>&1 || die "$TAG has no compose.yaml"

echo "Deploying $IMAGE:$TAG ($LOCAL) to $HOST:$APP_DIR"
# compose.yaml comes from the tag itself; the rest runs on the mini PC.
git show "$LOCAL:compose.yaml" | ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST" \
    "cat > '$APP_DIR/compose.yaml.new'"

ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST" bash -s -- "$TAG" "$IMAGE" "$APP_DIR" <<'REMOTE'
set -Eeuo pipefail
trap '' HUP PIPE  # an ssh drop must not kill a half-done deploy
TAG="$1" IMAGE="$2"
cd "$3"
mkdir -p "$HOME/tpt-deploys"
exec > >(tee -p "$HOME/tpt-deploys/$(date +%Y%m%d-%H%M%S)-$TAG.log") 2>&1

setenv() { # setenv KEY VALUE: replace or append in .env (compose reads it too)
    if grep -q "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi
}
healthy() {
    local i s
    for i in $(seq 1 40); do
        s="$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q app)" 2>/dev/null || true)"
        [ "$s" = healthy ] && return 0
        [ "$s" = unhealthy ] && return 1
        sleep 3
    done
    return 1
}

PREV_TAG="$(sed -n 's/^TAG=//p' .env)"
PREV_IMAGE="$(sed -n 's/^IMAGE=//p' .env)"
echo "prev ${PREV_IMAGE:-tpt-rfid}:${PREV_TAG:-local}, new $IMAGE:$TAG"

echo "== pull"
docker image inspect "$IMAGE:$TAG" >/dev/null 2>&1 || docker pull -q "$IMAGE:$TAG"

echo "== backup"
if [ -n "$(docker compose ps -q --status running app)" ]; then
    # </dev/null: this script arrives on stdin, and exec would swallow the rest.
    docker compose exec -T app python deploy/jetson/backup_db.py </dev/null
else
    echo "app not running, no backup"
fi

echo "== switch"
cp compose.yaml compose.yaml.prev
cp .env .env.prev
mv compose.yaml.new compose.yaml
setenv IMAGE "$IMAGE"
setenv TAG "$TAG"
docker compose stop app
docker compose up -d --no-build app

echo "== health"
if healthy; then
    echo "deployed $TAG"
    exit 0
fi
echo "== $TAG not healthy: rollback"
docker compose logs --tail 40 app || true
mv compose.yaml.prev compose.yaml
mv .env.prev .env
docker compose stop app
docker compose up -d --no-build app
healthy && echo "rolled back to ${PREV_TAG:-local}" || echo "ROLLBACK NOT HEALTHY: check now"
exit 1
REMOTE
