#!/usr/bin/env bash
# Database dump and storage archive into /opt/oly/backups, newest 14 of each kept. Run on the server (cron: daily).
set -euo pipefail
cd "$(dirname "$0")"
OUT=backups; mkdir -p "$OUT"
TS="$(date -u +%Y%m%d%H%M%S)"
docker exec oly-db pg_dump -U oly -Fc oly > "$OUT/db-$TS.dump.tmp" && mv "$OUT/db-$TS.dump.tmp" "$OUT/db-$TS.dump"
docker run --rm --entrypoint tar -v oly_storage:/s:ro -v "$PWD/$OUT:/b" "oly-hub:$(cat .current_tag 2>/dev/null || echo current)" czf "/b/storage-$TS.tgz" -C /s . 2>/dev/null || echo "storage archive skipped" >&2
for p in db storage; do ls -1t "$OUT"/$p-* 2>/dev/null | tail -n +15 | xargs -r rm -f; done
echo "backup $TS done ($(du -sh "$OUT" | cut -f1))"
