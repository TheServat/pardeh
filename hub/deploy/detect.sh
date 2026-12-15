#!/usr/bin/env bash
# Read-only look at the server before installing: changes nothing. Usage: bash hub/deploy/detect.sh
set -euo pipefail
. "$(dirname "$0")/_common.sh"
rssh "EDGE_NETWORK=$EDGE_NETWORK EDGE_CADDY=$EDGE_CADDY bash -s" <<'REMOTE'
echo "== system"; . /etc/os-release; echo "$PRETTY_NAME"; free -m | sed -n 1,3p; df -h / | tail -1
echo "== docker"; docker --version; docker compose version
echo "== who owns 80/443"; (ss -ltnp 2>/dev/null || true) | grep -E ':(80|443)\b' || echo "nothing listening"
echo "== containers"; docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}'
echo "== proxy network (Caddy)"; docker network inspect "$EDGE_NETWORK" --format '{{range .IPAM.Config}}subnet {{.Subnet}}{{end}}' 2>/dev/null || echo "network $EDGE_NETWORK not found"
echo "== existing Pisheyar"; ls -la /opt/oly 2>/dev/null || echo "/opt/oly does not exist yet"
echo "== Caddyfile mount"; docker inspect "$EDGE_CADDY" --format '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{"\n"}}{{end}}' 2>/dev/null | grep -i caddy || true
REMOTE
