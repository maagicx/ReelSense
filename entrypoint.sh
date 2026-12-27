#!/bin/sh
set -eu
# Never start with a missing policy, even on a Docker-managed restart.
/usr/local/bin/python -I -S /app/egress_guard.py install
# Remove network administration before inspecting data or copying cookies.
exec setpriv --bounding-set=-net_admin --no-new-privs /bin/sh /app/storage-init.sh "$@"
