#!/bin/sh
set -eu
if [ -d /scratch ]; then
    export TMP_DIR=/scratch TMPDIR=/scratch
fi
find /data \! -user app -exec chown app:app {} +
if { [ -n "${COOKIE_OWNER_ID:-}" ] || [ "${COOKIE_SHARED:-0}" = 1 ]; } && [ -n "${COOKIES_FILE:-}" ] && [ -f "$COOKIES_FILE" ]; then
    # Open the read-only mount before dropping privileges. Only the app user
    # parses the stream and creates a filtered file on its private tmpfs.
    [ ! -L "$COOKIES_FILE" ] || exit 1
    COOKIES_FILE=$(setpriv --reuid=app --regid=app --clear-groups --inh-caps=-all --ambient-caps=-all \
        --bounding-set=-all --no-new-privs /usr/local/bin/python -I -S /app/cookie_store.py < "$COOKIES_FILE")
    export COOKIES_FILE
fi
export HOME=/home/app
# Even the zombie reaper runs as app with an empty capability bounding set.
exec setpriv --reuid=app --regid=app --clear-groups --inh-caps=-all --ambient-caps=-all \
    --bounding-set=-all --no-new-privs /usr/bin/tini -- \
    /usr/local/bin/python -I -S /app/egress_guard.py start "$@"
