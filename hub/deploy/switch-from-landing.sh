#!/usr/bin/env bash
# Points pisheyar.com at the Hub (oly-hub:80) instead of the temporary static landing (oly-web:80), replaces the pisheyar.yaadestan.ir
# fallback block with hub/deploy/oly-fallback.caddy (API and /up to the Hub, 404 for the rest), validates the Caddy config,
# reloads gracefully, checks both sites, and removes the oly-landing project. One backup, rolls back on any failure.
# Run it after deploy.sh succeeded. Usage: bash hub/deploy/switch-from-landing.sh
set -euo pipefail
. "$(dirname "$0")/_common.sh"
FALLBACK_B64="$(base64 < "$HERE/oly-fallback.caddy" | tr -d '\n')"
rssh "BASE=$BASE EDGE_CADDY=$EDGE_CADDY EDGE_CADDYFILE=$EDGE_CADDYFILE FALLBACK_B64=$FALLBACK_B64 bash -s" <<'REMOTE'
set -euo pipefail
CADDY=$EDGE_CADDY
FILE=$EDGE_CADDYFILE
if ! grep -q 'oly-web:80' "$FILE"; then
  grep -q 'pisheyar.com' "$FILE" && grep -q 'oly-hub:80' "$FILE" && echo "pisheyar.com already points at the Hub; only the fallback block is refreshed" \
    || { echo "no oly-web:80 upstream in $FILE" >&2; exit 1; }
fi
docker exec oly-hub wget -q -O /dev/null http://127.0.0.1/up || { echo "the Hub is not healthy: run deploy.sh first" >&2; exit 1; }
BAK="$FILE.bak-$(date -u +%Y%m%d%H%M%S)"
cp -a "$FILE" "$BAK"
# Write in place (same inode): the file is bind-mounted into the container, a replaced file would go stale.
# The pisheyar.yaadestan.ir block (top-level, ends at the first line that is exactly "}") is dropped and the new one appended.
echo "$FALLBACK_B64" | base64 -d > /tmp/oly-fallback.caddy
awk '/^(oly|pisheyar)\.yaadestan\.ir[ ]*\{/ {skip=1} !skip {print} skip && /^\}/ {skip=0}' "$FILE" | sed 's/oly-web:80/oly-hub:80/' > /tmp/Caddyfile.oly
{ cat /tmp/Caddyfile.oly; echo; cat /tmp/oly-fallback.caddy; } > /tmp/Caddyfile.oly2
cat /tmp/Caddyfile.oly2 > "$FILE"
rollback() { cat "$BAK" > "$FILE"; docker exec "$CADDY" caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1 || true; echo "rolled back to $BAK" >&2; exit 1; }
docker exec "$CADDY" caddy validate --config /etc/caddy/Caddyfile >/dev/null 2>&1 || { echo "caddy validate failed" >&2; rollback; }
docker exec "$CADDY" caddy reload --config /etc/caddy/Caddyfile || rollback
sleep 2
curl -fsS --max-time 15 -k --resolve pisheyar.com:443:127.0.0.1 -o /dev/null https://pisheyar.com/up || { echo "pisheyar.com does not answer through Caddy" >&2; rollback; }
curl -fsS --max-time 15 -k --resolve pisheyar.yaadestan.ir:443:127.0.0.1 -o /dev/null https://pisheyar.yaadestan.ir/up || { echo "pisheyar.yaadestan.ir /up does not answer through Caddy" >&2; rollback; }
[ "$(curl -s --max-time 15 -k --resolve pisheyar.yaadestan.ir:443:127.0.0.1 -o /dev/null -w '%{http_code}' https://pisheyar.yaadestan.ir/)" = 404 ] || { echo "pisheyar.yaadestan.ir serves the website: it must answer 404" >&2; rollback; }
echo "pisheyar.com now served by the Hub (backup of the Caddyfile: $BAK)"
if [ -f /opt/oly/landing/compose.yml ]; then docker compose -p oly-landing -f /opt/oly/landing/compose.yml down && echo "temporary landing removed (files kept in /opt/oly/landing)"; fi
REMOTE
