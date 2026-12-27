#!/bin/bash
# Creates fresh, empty user/network namespaces. No Docker or external traffic.
set -eu
cd "$(dirname "$0")"
for mode in fault offline offline; do
    rc=0
    timeout 100 unshare -Urn env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin RS_PRIVATE_LAB=1 /usr/bin/python3 -Bu probe.py "$mode" || rc=$?
    if [ "$mode" = fault ]; then test "$rc" = 42; else test "$rc" = 0; fi
done
