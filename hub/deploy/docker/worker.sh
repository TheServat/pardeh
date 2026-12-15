#!/bin/sh
# One container for the queue worker and the scheduler. If either dies the container exits, and Docker restarts it.
cd /var/www/html || exit 1
php artisan schedule:work &
SCHED=$!
php artisan queue:work --sleep=3 --tries=3 --max-time=3600 --memory=96 &
WORK=$!
trap 'kill $SCHED $WORK 2>/dev/null; wait' TERM INT
# wait -n is not in busybox sh: poll both.
while kill -0 $SCHED 2>/dev/null && kill -0 $WORK 2>/dev/null; do sleep 5; done
kill $SCHED $WORK 2>/dev/null
exit 1
