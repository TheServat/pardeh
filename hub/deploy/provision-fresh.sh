#!/usr/bin/env bash
# ONLY for a dedicated, empty VPS that nothing else uses. It installs Docker and starts a Caddy that serves pisheyar.com
# with automatic HTTPS. DO NOT run it on a server that already hosts other sites: use install-coexist.sh there.
# Usage: bash hub/deploy/provision-fresh.sh --i-understand-this-is-a-dedicated-vps
set -euo pipefail
. "$(dirname "$0")/_common.sh"
[ "${1:-}" = "--i-understand-this-is-a-dedicated-vps" ] || { sed -n 2,5p "$0"; exit 1; }
echo "!!! This will install Docker and bind ports 80/443 on $HOST."
read -r -p "Type the host name to confirm ($HOST): " a; [ "$a" = "$HOST" ] || exit 1
tar -C "$HERE" -czf - oly.caddy | rssh "mkdir -p $BASE && tar -xzf - -C $BASE"
rssh "BASE=$BASE EDGE_NETWORK=$EDGE_NETWORK bash -s" <<'REMOTE'
set -euo pipefail
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
docker network inspect "$EDGE_NETWORK" >/dev/null 2>&1 || docker network create "$EDGE_NETWORK"
mkdir -p "$BASE/caddy"
cp "$BASE/oly.caddy" "$BASE/caddy/Caddyfile"
docker rm -f oly-caddy >/dev/null 2>&1 || true
docker run -d --name oly-caddy --restart unless-stopped --network "$EDGE_NETWORK" -p 80:80 -p 443:443 \
  -v "$BASE/caddy/Caddyfile:/etc/caddy/Caddyfile:ro" -v oly_caddy_data:/data caddy:2-alpine
echo "Caddy is up. Now run install-coexist.sh and deploy.sh from your computer (the name is kept for the network)."
REMOTE
