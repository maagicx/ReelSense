#!/bin/sh
set -eu
if [ -d /scratch ]; then
    export TMP_DIR=/scratch TMPDIR=/scratch
fi
find /data \! -user app -exec chown app:app {} +
if [ -n "${COOKIE_OWNER_ID:-}" ] && [ -n "${COOKIES_FILE:-}" ] && [ -f "$COOKIES_FILE" ]; then
    install -m 600 -o app -g app "$COOKIES_FILE" /tmp/cookies.mounted.txt
    export COOKIES_FILE=/tmp/cookies.mounted.txt
fi
export HOME=/home/app
# Even the zombie reaper runs as app with an empty capability bounding set.
exec setpriv --reuid=app --regid=app --clear-groups --inh-caps=-all --ambient-caps=-all \
    --bounding-set=-all --no-new-privs /usr/bin/tini -- \
    /usr/local/bin/python -I -S /app/egress_guard.py start "$@"
