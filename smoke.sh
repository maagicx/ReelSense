#!/bin/sh
# Functional check of a freshly built image, run by release.ps1 after /healthz passes:
# can yt-dlp still resolve real videos to downloadable formats? A nightly that starts
# fine but can't extract (the usual way a bad one fails) makes this exit non-zero,
# and the launcher rolls back. Proves yt-dlp works, not that it is safe.
#
#   docker exec -u app -e HOME=/home/app reelsense-server sh /app/smoke.sh [url ...]
#
# All smoke checks are anonymous, including scheduled updates.

[ $# -gt 0 ] || set -- \
    "https://www.youtube.com/watch?v=jNQXAC9IVRw"

fail=0
if python -c "import curl_cffi" 2>/dev/null; then
    echo "ok   curl-cffi present (browser impersonation)"
else
    echo "FAIL curl-cffi missing: TikTok and other protected sites will break"
    fail=1
fi

resolve() {
    yt-dlp --ignore-config --no-cookies --no-playlist --socket-timeout 20 -f "bestaudio/best" \
        --print "%(format_id)s" "$1" >/dev/null 2>&1
}

for url in "$@"; do
    if resolve "$url"; then
        echo "ok   public fixture resolved"
    else
        echo "FAIL fixture"
        echo "Extractor could not resolve the smoke fixture."
        fail=1
    fi
done

exit $fail
