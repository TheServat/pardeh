# Pisheyar Hub application image (php-fpm and the artisan worker use the same image). Build context: hub/
#   docker build -f deploy/Dockerfile --target app -t oly-hub:TAG .
#   docker build -f deploy/Dockerfile --target web -t oly-hub-web:TAG .
FROM composer:2 AS vendor
WORKDIR /app
COPY composer.json composer.lock ./
# No scripts yet (the app code is not copied), platform checks off: the final image has the extensions.
RUN composer install --no-dev --no-scripts --no-autoloader --prefer-dist --no-interaction --ignore-platform-reqs
COPY . .
RUN composer dump-autoload --optimize --classmap-authoritative --no-dev --no-scripts

# Web tier: nginx with only the public files baked in (static assets), PHP requests go to the app container.
FROM nginx:1.27-alpine AS web
COPY deploy/docker/nginx.conf /etc/nginx/nginx.conf
COPY --from=vendor /app/public /var/www/html/public

# App tier (also used by the worker).
FROM php:8.3-fpm-alpine AS app
RUN apk add --no-cache libpq libwebp libavif libjpeg-turbo libpng tzdata \
 && apk add --no-cache --virtual .build $PHPIZE_DEPS postgresql-dev libwebp-dev libavif-dev libjpeg-turbo-dev libpng-dev \
 && docker-php-ext-configure gd --with-webp --with-avif --with-jpeg \
 && docker-php-ext-install -j1 pdo_pgsql gd exif opcache \
 && apk del .build \
 && rm -rf /tmp/* /var/cache/apk/*
COPY deploy/docker/php.ini /usr/local/etc/php/conf.d/zz-oly.ini
COPY deploy/docker/www.conf /usr/local/etc/php-fpm.d/zz-oly.conf
WORKDIR /var/www/html
COPY --from=vendor --chown=www-data:www-data /app /var/www/html
COPY deploy/docker/entrypoint.sh /usr/local/bin/oly-entrypoint
COPY deploy/docker/worker.sh /usr/local/bin/oly-worker
RUN chmod +x /usr/local/bin/oly-entrypoint /usr/local/bin/oly-worker \
 && mkdir -p storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache \
 && chown -R www-data:www-data storage bootstrap/cache
ENTRYPOINT ["oly-entrypoint"]
CMD ["php-fpm"]
