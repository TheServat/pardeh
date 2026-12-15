#!/usr/bin/env bash
# Runs a command in the official php:8.3-cli image (no local PHP needed): ./run.sh vendor/bin/phpunit
set -euo pipefail
cd "$(dirname "$0")"
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W 2>/dev/null || pwd):/app" -w /app -e APP_ENV=testing oly-hub-test php -d memory_limit=1G "$@"
