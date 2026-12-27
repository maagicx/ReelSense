#!/bin/bash
# Local Linux test host only. No Docker, live environment files or application data.
set -euo pipefail
cd "$(dirname "$0")/.."
test -x .venv/bin/python
run_case() {
    systemd-run --user --quiet --pipe --wait --collect --working-directory="$PWD" \
        -p MemoryMax=6G -p CPUQuota=400% -p TasksMax=256 -p MemorySwapMax=0 -p RuntimeMaxSec=180 \
        /usr/bin/unshare --user --map-root-user --net --mount --propagation private \
        /usr/bin/env -i PATH=/usr/bin:/bin /bin/bash -s -- "$@" <<'WORKER'
set -euo pipefail
cg="/sys/fs/cgroup$(awk -F: '$1=="0"{print $3}' /proc/self/cgroup)"
test "$(cat "$cg/memory.max")" = 6442450944
test "$(cat "$cg/pids.max")" = 256
awk '$1/$2!=4 {exit 1}' "$cg/cpu.max"
test "$(awk -F: 'NR>2{gsub(/ /,"",$1); print $1}' /proc/net/dev)" = lo
d=$(mktemp -d)
trap 'umount "$d" && rmdir "$d"' EXIT
mount -t tmpfs -o "size=$1,noexec,nosuid,nodev" tmpfs "$d"
shift
export TMPDIR="$d" TMP_DIR="$d" PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1
load_case() {
    timeout 120 .venv/bin/python tests/release_workload.py "$@"
    test "$(df -B1 --output=used "$d" | tail -1 | tr -d ' ')" = 0
}
load_case "$@"
if [[ "$*" == *--expect-full* ]]; then load_case 2 1; fi
if [[ "$*" == *--output* ]]; then
    for i in {2..10}; do load_case "$@"; done
fi
echo "memory_peak_bytes=$(cat "$cg/memory.peak") tasks_peak=$(cat "$cg/pids.peak")"
awk '$1=="oom_kill" || $1=="oom" {print; if ($2) exit 1}' "$cg/memory.events"
awk '$1=="max" {print "task_limit_hits",$2; if ($2) exit 1}' "$cg/pids.events"
WORKER
}
for size in 64 256 512; do
    run_case 2g 1 "$size"
    run_case 2g 2 "$size"
done
run_case 2g 2 512 --output 200
run_case 96m 2 64 --expect-full
