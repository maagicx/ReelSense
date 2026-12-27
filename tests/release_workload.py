"""Provider-free queue and scratch exercise. Run in a disposable Linux process."""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
import errno
import json
import os
from pathlib import Path
import resource
import subprocess
import tempfile
import threading
import time
from unittest.mock import patch

import admission
import media

MIB = 1024**2


def metric(name):
    try:
        return int((Path("/sys/fs/cgroup") / name).read_text())
    except (OSError, ValueError):
        return None


async def exercise(root, jobs, size, output, expect_full=False):
    queue = admission.Admission(jobs, 10, 4)
    hold = asyncio.Event()
    barrier = threading.Barrier(jobs, timeout=60)
    started = time.monotonic()
    block = bytes(MIB)
    fixture = root / "source.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=320x180:rate=10", "-f", "lavfi", "-i", "sine=frequency=440",
                    "-t", "2", "-threads", "1", "-c:v", "mpeg4", "-c:a", "aac", str(fixture)],
                   check=True, timeout=30)
    before = {p.name for p in root.iterdir()}
    peak = 0

    def process(tag):
        nonlocal peak
        try:
            guard = media._download_guard(size * MIB)
            with (root / (tag + ".part")).open("xb") as f:
                for i in range(size):
                    f.write(block)
                    guard({"downloaded_bytes": (i + 1) * MIB})
            # Separate real codec work from synthetic byte pressure.
            if not media._grab(str(fixture), 0.5):
                raise RuntimeError("JPEG extraction failed")
            if not media.cut_clip(str(fixture), 0, 1, str(root / (tag + ".mp3"))):
                raise RuntimeError("Clip conversion failed")
            with (root / (tag + ".padding")).open("xb") as f:
                for _ in range(output):
                    f.write(block)
            barrier.wait()
            peak = sum(p.stat().st_blocks * 512 for p in root.iterdir())
            barrier.wait()
        except BaseException:
            barrier.abort()
            raise
        finally:
            media.cleanup(tag)

    async def run(i):
        async with queue.slot(str(i)):
            if i < jobs:
                await hold.wait()
                await admission.offload(process, "load-%d-" % i)

    tasks = [asyncio.create_task(run(i)) for i in range(jobs + 10)]
    await asyncio.sleep(0)
    if (queue.running, queue.waiting) != (jobs, 10):
        raise RuntimeError("Unexpected admission counts")
    try:
        async with queue.slot("overflow"):
            raise RuntimeError("Overflow admitted")
    except admission.Busy:
        pass
    tasks[-1].cancel()
    await asyncio.gather(tasks.pop(), return_exceptions=True)
    if queue.waiting != 9:
        raise RuntimeError("Cancellation did not release waiting slot")
    hold.set()
    pending = set(tasks)
    samples = []
    while pending:
        samples.append(metric("memory.current"))
        _, pending = await asyncio.wait(pending, timeout=0.05)
        if time.monotonic() - started > 150:
            raise RuntimeError("Workload stalled")
    results = await asyncio.gather(*tasks, return_exceptions=True)
    if queue.running or queue.waiting or queue.counts or before != {p.name for p in root.iterdir()}:
        raise RuntimeError("Leaked slot or temporary file")
    async with queue.slot("recovery"):
        pass
    failures = [r for r in results if isinstance(r, BaseException)]
    if expect_full:
        if not any(isinstance(r, OSError) and r.errno == errno.ENOSPC for r in failures):
            raise RuntimeError("Expected scratch exhaustion was not observed")
        failures = [r for r in failures if not isinstance(r, threading.BrokenBarrierError)
                    and not (isinstance(r, OSError) and r.errno == errno.ENOSPC)]
    if failures:
        raise failures[0]
    return dict(active=jobs, waiting=10, overflow_rejected=True, queued_cancelled=True,
                source_mib=size, extra_output_mib=output, enospc=expect_full,
                scratch_mib=None if expect_full else round(peak / MIB, 2),
                seconds=round(time.monotonic() - started, 3), cleanup=True, slots_recovered=True,
                process_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                largest_child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                sampled_memory_bytes=max((s for s in samples if s is not None), default=None),
                cgroup_peak_bytes=metric("memory.peak"), cgroup_pids_peak=metric("pids.peak"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("jobs", type=int, choices=[1, 2])
    parser.add_argument("size", type=int, choices=[1, 64, 256, 512])
    parser.add_argument("--output", type=int, choices=[0, 200], default=0)
    parser.add_argument("--expect-full", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
        with patch.object(media, "TMP", directory):
            loop = asyncio.new_event_loop()
            try:
                with ThreadPoolExecutor(args.jobs) as workers:
                    loop.set_default_executor(workers)
                    print(json.dumps(loop.run_until_complete(
                        exercise(Path(directory), args.jobs, args.size, args.output, args.expect_full))))
            finally:
                loop.close()
