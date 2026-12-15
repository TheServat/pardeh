#!/usr/bin/env bash
# Restore a backup made by backup.sh. Usage on the server:  ./restore.sh <timestamp>   (e.g. 20261214040000)
# Stops the app and worker, replaces the database and storage, starts them again.
set -euo pipefail
cd "$(dirname "$0")"
TS="${1:?usage: restore.sh <timestamp>}"
test -f "backups/db-$TS.dump" || { echo "no such backup: backups/db-$TS.dump" >&2; ls backups; exit 1; }
read -r -p "This REPLACES the current database with backup $TS. Type yes to continue: " a; [ "$a" = yes ] || exit 1
OLY_TAG="$(cat .current_tag 2>/dev/null || echo current)"; export OLY_TAG
docker compose stop web app worker
docker exec -i oly-db pg_restore -U oly -d oly --clean --if-exists --no-owner < "backups/db-$TS.dump"
if [ -f "backups/storage-$TS.tgz" ]; then
  docker run --rm --entrypoint sh -v oly_storage:/s -v "$PWD/backups:/b:ro" "oly-hub:$OLY_TAG" -c "rm -rf /s/* && tar xzf /b/storage-$TS.tgz -C /s"
fi
docker compose up -d
echo "restored $TS"
