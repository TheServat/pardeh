#!/usr/bin/env bash
# Runs the suite against real PostgreSQL 16 and MySQL 8.4 containers (needs Docker). Usage: tests/db.sh [pgsql|mysql] [phpunit args]
set -euo pipefail
cd "$(dirname "$0")/.."
engine="${1:-pgsql}"; shift || true
net=oly-hub-test-net
docker network create $net >/dev/null 2>&1 || true
case "$engine" in
  pgsql) img=postgres:16-alpine; envs="-e POSTGRES_PASSWORD=secret -e POSTGRES_DB=hub"; port=5432 ;;
  mysql) img=mysql:8.4; envs="-e MYSQL_ROOT_PASSWORD=secret -e MYSQL_DATABASE=hub"; port=3306 ;;
esac
name=oly-hub-test-$engine
docker rm -f $name >/dev/null 2>&1 || true
docker run -d --rm --name $name --network $net $envs $img $([ "$engine" = mysql ] && echo "--ngram_token_size=2") >/dev/null
trap 'docker rm -f $name >/dev/null 2>&1 || true' EXIT
for _ in $(seq 1 60); do
  if [ "$engine" = pgsql ]; then docker exec $name pg_isready -U postgres -d hub >/dev/null 2>&1 && break
  else docker exec $name mysqladmin ping -psecret --silent >/dev/null 2>&1 && break; fi
  sleep 2
done
sleep 3
MSYS_NO_PATHCONV=1 docker run --rm --network $net -v "$(pwd -W 2>/dev/null || pwd):/app" -w /app \
  -e DB_CONNECTION=$engine -e DB_HOST=$name -e DB_PORT=$port -e DB_DATABASE=hub \
  -e DB_USERNAME=$([ "$engine" = pgsql ] && echo postgres || echo root) -e DB_PASSWORD=secret -e HUB_TEST_ENGINE=$engine \
  oly-hub-test php -d memory_limit=1G vendor/bin/phpunit "$@"
