#!/usr/bin/env bash
# One-time preparation of /opt/oly on a server that already runs other things. It only creates /opt/oly, a random
# .env and copies helper scripts. It never touches ufw, sshd, the reverse proxy, system packages or other containers.
# Usage: bash hub/deploy/install-coexist.sh
set -euo pipefail
. "$(dirname "$0")/_common.sh"
echo "==> preparing $BASE on $HOST"
rssh "mkdir -p $BASE/backups"
tar -C "$HERE" -czf - backup.sh restore.sh oly.caddy .env.production.example | rssh "tar -xzf - -C $BASE && chmod +x $BASE/backup.sh $BASE/restore.sh"
rssh "BASE=$BASE EDGE_NETWORK=$EDGE_NETWORK bash -s" <<'REMOTE'
set -euo pipefail
cd "$BASE"
if [ -f .env ]; then echo "    .env exists, left untouched"; exit 0; fi
SUBNET="$(docker network inspect "$EDGE_NETWORK" --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}' 2>/dev/null || true)"
cp .env.production.example .env
KEY="base64:$(openssl rand -base64 32)"
PASS="$(openssl rand -hex 24)"
sed -i "s|^APP_KEY=.*|APP_KEY=$KEY|; s|^DB_PASSWORD=.*|DB_PASSWORD=$PASS|" .env
[ -n "$SUBNET" ] && sed -i "s|^HUB_TRUSTED_PROXIES=.*|HUB_TRUSTED_PROXIES=$SUBNET|" .env
chmod 600 .env
echo "    created $BASE/.env with a random APP_KEY and DB_PASSWORD (trusted proxy subnet: ${SUBNET:-not found, set it by hand})"
REMOTE
cat <<MSG

Next:
  1. Edit $BASE/.env on the server: mail (MAIL_*), Google keys if you want Google sign-in.
  2. bash hub/deploy/deploy.sh            (builds, uploads, migrates, starts, checks)
  3. bash hub/deploy/switch-from-landing.sh   (points pisheyar.com at the Hub, then removes the temporary landing)
  4. Add a daily backup:  0 4 * * * $BASE/backup.sh >> $BASE/backups/backup.log 2>&1
MSG
