# PHP 8.3 CLI with the database drivers the Hub supports (and GD with WebP/JPEG/PNG plus exif, like production), for running the
# test suite without a local PHP.
FROM php:8.3-cli
RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev libpng-dev libjpeg-dev libwebp-dev && rm -rf /var/lib/apt/lists/* \
    && docker-php-ext-configure gd --with-jpeg --with-webp \
    && docker-php-ext-install -j2 pdo_pgsql pdo_mysql gd exif
