#!/bin/sh
# Warm the framework caches from the real environment, then start the given command (php-fpm or the worker).
set -e
cd /var/www/html
if [ "${OLY_SKIP_CACHE:-0}" != "1" ]; then
  php artisan config:cache >/dev/null 2>&1 || true
  php artisan route:cache >/dev/null 2>&1 || true
  php artisan view:cache >/dev/null 2>&1 || true
fi
exec "$@"
