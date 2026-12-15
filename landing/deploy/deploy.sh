#!/usr/bin/env bash
# Deploy the Pisheyar landing to the server: build, upload as a new release, switch atomically, check, roll back on failure.
# Usage (Git Bash, WSL, Linux or macOS), from anywhere in the repository:   bash landing/deploy/deploy.sh
# Uses your normal ssh login (it asks for the password once, or uses your own key). Nothing secret is stored.
set -euo pipefail
# The server address is not kept in the repository: set OLY_HOST (user@host) or create the untracked hub/deploy/deploy.local.env.
ENV_FILE="${OLY_DEPLOY_ENV:-$(dirname "$0")/../../hub/deploy/deploy.local.env}"
[ -f "$ENV_FILE" ] && . "$ENV_FILE"
HOST="${OLY_HOST:?set OLY_HOST (user@server) or create hub/deploy/deploy.local.env}"
BASE=/opt/oly/landing
KEEP=5
cd "$(dirname "$0")/../.."

echo "==> building"
python landing/build.py >/dev/null
TS="$(date -u +%Y%m%d%H%M%S)"

# Runs on the server. Its stdin is the release archive. Unpacks into releases/$TS, switches `current` atomically,
# checks through the web container, switches back if the check fails, keeps the last $KEEP releases.
read -r -d '' REMOTE <<'SCRIPT' || true
set -euo pipefail
cd "$BASE/www"
mkdir -p "releases/$TS"
tar -xzf - -C "releases/$TS"
PREV="$(readlink current 2>/dev/null || true)"
ln -sfn "releases/$TS" current.new && mv -Tf current.new current
if docker exec oly-web wget -q -O /dev/null http://127.0.0.1/ && docker exec oly-web wget -q -O /dev/null http://127.0.0.1/en/; then
  echo "    live: $TS (previous: ${PREV:-none})"
else
  echo "    CHECK FAILED, rolling back to ${PREV:-nothing}" >&2
  if [ -n "$PREV" ]; then ln -sfn "$PREV" current.new && mv -Tf current.new current; fi
  rm -rf "releases/$TS"
  exit 1
fi
ls -1d releases/*/ | sort | head -n -"$KEEP" | xargs -r rm -rf
SCRIPT

echo "==> uploading release $TS to $HOST"
tar -C landing/dist -czf - . | ssh "$HOST" "TS=$TS BASE=$BASE KEEP=$KEEP bash -c $(printf '%q' "$REMOTE")"

echo "==> checking https://pisheyar.com"
if curl -fsS --max-time 15 -o /dev/null https://pisheyar.com/; then echo "    OK"; else echo "    the site did not answer yet (Cloudflare or DNS?)" >&2; fi
