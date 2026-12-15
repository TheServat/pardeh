#!/usr/bin/env bash
# Build the Hub images on this computer, ship them to the server, migrate, start, health-check, roll back on failure.
# Usage: bash hub/deploy/deploy.sh          (needs Docker locally; the 1.9 GB server never compiles anything)
set -euo pipefail
. "$(dirname "$0")/_common.sh"
KEEP=3
TS="$(date -u +%Y%m%d%H%M%S)"

echo "==> building images $TS"
docker build -q -f "$HUB/deploy/Dockerfile" --platform linux/amd64 --target app -t "oly-hub:$TS" "$HUB" >/dev/null
docker build -q -f "$HUB/deploy/Dockerfile" --platform linux/amd64 --target web -t "oly-hub-web:$TS" "$HUB" >/dev/null

echo "==> uploading to $HOST"
docker save "oly-hub:$TS" "oly-hub-web:$TS" | gzip -1 | rssh "gunzip | docker load >/dev/null"
rssh "cp -f $BASE/docker-compose.yml $BASE/docker-compose.prev.yml 2>/dev/null || true"
tar -C "$HERE" -czf - docker-compose.yml backup.sh restore.sh | rssh "tar -xzf - -C $BASE && chmod +x $BASE/backup.sh $BASE/restore.sh"

echo "==> switching"
rssh "TS=$TS BASE=$BASE KEEP=$KEEP bash -s" <<'REMOTE'
set -euo pipefail
cd "$BASE"
test -f .env || { echo "missing $BASE/.env: run install-coexist.sh first" >&2; exit 1; }
PREV="$(cat .current_tag 2>/dev/null || true)"
export OLY_TAG="$TS"
docker compose up -d db
# A dump before every migration: migrations are forward-only, the dump is the way back for data.
if [ -n "$PREV" ]; then ./backup.sh >/dev/null 2>&1 || echo "    (backup skipped)"; fi
if ! docker compose run --rm --no-deps -T app php artisan migrate --force; then
  echo "    MIGRATION FAILED, nothing was switched" >&2; exit 1
fi
docker compose up -d --remove-orphans
ok=0
for i in $(seq 1 30); do
  if [ "$(docker inspect -f '{{.State.Health.Status}}' oly-app 2>/dev/null)" = healthy ] && docker exec oly-hub wget -q -O /dev/null http://127.0.0.1/up 2>/dev/null; then ok=1; break; fi
  sleep 3
done
if [ "$ok" != 1 ]; then
  echo "    HEALTH CHECK FAILED, rolling back to ${PREV:-nothing}" >&2
  if [ -n "$PREV" ]; then OLY_TAG="$PREV" docker compose up -d; fi
  exit 1
fi
echo "$TS" > .current_tag
docker tag "oly-hub:$TS" oly-hub:current; docker tag "oly-hub-web:$TS" oly-hub-web:current
# Keep the newest $KEEP releases of our own images only (never a global prune).
for repo in oly-hub oly-hub-web; do
  docker images "$repo" --format '{{.Tag}}' | grep -E '^[0-9]{14}$' | sort -r | tail -n +$((KEEP+1)) | xargs -r -I{} docker rmi "$repo:{}" >/dev/null 2>&1 || true
done
echo "    live: $TS (previous: ${PREV:-none})"
docker compose ps --format 'table {{.Name}}\t{{.Status}}'
REMOTE

echo "==> checking https://pisheyar.com/up"
if curl -fsS --max-time 15 -o /dev/null https://pisheyar.com/up; then echo "    OK (once pisheyar.com points at the Hub)"; else echo "    not answering through Caddy yet: run switch-from-landing.sh if you have not" >&2; fi
