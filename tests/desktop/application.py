"""Disposable lab only. The server and driver communicate on container loopback."""
import faulthandler
import json
import os
import signal
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from cgroup_metrics import controller_metrics, resolve_controllers

port = int(os.environ["LAB_PORT"])
origin = f"http://127.0.0.1:{port}"
data = Path(os.environ["FASTMCP_HOME"])
scratch = Path(os.environ["TMP_DIR"])
release = data / "release"
fixture = data / "source.mp4"
assert os.environ["DEPLOYMENT_ENV"] == "test" and port > 10000


def serve():
    if os.getenv("LAB_FAULT") == "health":
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class Unhealthy(BaseHTTPRequestHandler):
            def do_GET(self):
                (data / "point").write_text("health")
                self.send_error(503)

        HTTPServer(("127.0.0.1", port), Unhealthy).serve_forever()
        return
    from unittest.mock import patch
    import signin
    with patch.object(signin, "build", return_value=None):
        import server as s
    from fastmcp.server.dependencies import get_http_headers
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    def claims():
        uid = get_http_headers().get("x-lab-id", "missing")
        return dict(sub=uid, email_verified=True, email="lab@example.org")

    class Provider(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.rfile.read(int(self.headers["Content-Length"]))
            body = json.dumps({"results": {"utterances": [
                dict(transcript="Lab audio.", speaker=0, start=0, end=1)]}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def download(url, tag, section):
        hold = "hold" in url
        limit = int(url.split("hold-")[1].split("-")[0]) if hold else 1
        assert limit in (1, 64, 256, 512)
        guard = s.media._download_guard(s.media.DOWNLOAD_MAX_MB * 1024**2)
        with (scratch / (tag + ".part")).open("xb") as stream:
            block = bytes(1024**2)
            for i in range(limit):
                stream.write(block)
                guard({"downloaded_bytes": (i + 1) * len(block)})
        if limit == 512:
            with (scratch / (tag + ".padding")).open("xb") as stream:
                for _ in range(200):
                    stream.write(block)
        if hold:
            end = time.monotonic() + 45
            while not release.exists():
                if time.monotonic() > end:
                    raise RuntimeError("lab gate timeout")
                time.sleep(.05)
        if "deadline" in url:
            s.media._deadline.set(time.monotonic() - 1)
            s.media.remaining(1)
        assert s.media._grab(str(fixture), .5)
        return s.media.cut_clip(str(fixture), 0, 1, str(scratch / (tag + ".mp3")))

    assert s.CONCURRENCY == 2 and s.QUEUE.limit == 12
    if not fixture.exists():
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=320x180:rate=10", "-f", "lavfi", "-i", "sine=frequency=440",
                        "-t", "2", "-threads", "1", "-c:v", "mpeg4", "-c:a", "aac", str(fixture)],
                       check=True, timeout=30)
    provider = ThreadingHTTPServer(("127.0.0.1", port + 1), Provider)
    threading.Thread(target=provider.serve_forever, daemon=True).start()
    s.deepgram.API_URL = origin.rsplit(":", 1)[0] + f":{port+1}/listen"
    s._claims = claims
    s.media.probe = lambda url, *a, **k: dict(video_key="lab:" + url, url=url, duration=2,
                                             title="Synthetic", platform="fixture")
    # The real server masks unexpected worker exceptions. Keep the cause in
    # the disposable synthetic server log for the diagnostic collector.
    def diagnostic_download(*args, **kwargs):
        try:
            return download(*args, **kwargs)
        except Exception:
            traceback.print_exc()
            raise

    s.media.download_audio = diagnostic_download
    s.uvicorn.run(s.build_app(), host="127.0.0.1", port=port, log_level="warning")


def call(tool, user="user", args=None, timeout=60):
    body = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=tool, arguments=args or {}))
    response = requests.post(origin + "/mcp", json=body, timeout=timeout,
                             headers={"Accept": "application/json, text/event-stream", "X-Lab-Id": user})
    response.raise_for_status()
    if "text/event-stream" in response.headers["Content-Type"]:
        msg = next(json.loads(x[6:]) for x in response.text.splitlines()
                   if x.startswith("data: {") and json.loads(x[6:]).get("id") == 1)
    else:
        msg = response.json()
    if "error" in msg:
        raise RuntimeError(f"{tool} RPC code={msg['error'].get('code')}")
    result = msg["result"]
    text = result["content"][0]["text"]
    if result.get("isError"):
        if "busy" in text.lower():
            return {"busy": True}
        raise RuntimeError(text[:100])
    return result.get("structuredContent") or json.loads(text)


def job(name, user, timeout=60):
    return call("transcribe_video", user, dict(url="https://example.org/" + name, segments=True), timeout)


def wait_for(active, waiting, partials=None):
    until = time.monotonic() + 20
    while time.monotonic() < until:
        h = call("health", timeout=5)
        if h["concurrency"] != 2 or h["cache_policy"] != "private":
            raise RuntimeError(f"unexpected concurrency={h['concurrency']} cache policy={h['cache_policy']}")
        if (h["active_jobs"], h["waiting_jobs"]) == (active, waiting):
            if partials is None or len(list(scratch.glob("*.part"))) == partials:
                return
        time.sleep(.1)
    raise RuntimeError(f"expected active={active} waiting={waiting} partials={partials}, "
                       f"observed active={h['active_jobs']} waiting={h['waiting_jobs']} "
                       f"partials={len(list(scratch.glob('*.part')))}")


def check_health():
    r = requests.get(origin + "/healthz", timeout=3)
    if r.status_code != 200 or r.text != "ok":
        raise RuntimeError(f"health endpoint returned HTTP {r.status_code} or unexpected body")


def completed(future):
    result = future.result()
    if result.get("status") != "done":
        raise RuntimeError(f"job failed: status={result.get('status')} error={result.get('error')}")
    return result


def workload():
    wait_for(0, 0)
    baseline = set(scratch.iterdir())
    for size in (64, 256, 512):
        print(f"phase=overlap source_mib={size}")
        release.unlink(missing_ok=True)
        with ThreadPoolExecutor(2) as pair:
            try:
                wave = [pair.submit(job, f"hold-{size}-{i}", str(i)) for i in range(2)]
                wait_for(2, 0, 2)
                required = 2 * (size + (200 if size == 512 else 0)) * 1024**2
                until = time.monotonic() + 20
                while True:
                    allocated = sum(p.stat().st_blocks * 512 for p in scratch.glob("*")
                                    if p.name not in {b.name for b in baseline})
                    if allocated >= required:
                        break
                    if time.monotonic() > until:
                        raise RuntimeError(f"overlap bytes expected={required} observed={allocated}")
                    time.sleep(.1)
                check_health()
                print(json.dumps(dict(source_mib=size, scratch_overlap_bytes=allocated)))
            finally:
                release.touch()
            for future in wave:
                completed(future)
        wait_for(0, 0)
        assert set(scratch.iterdir()) == baseline
    release.unlink()
    print("phase=queue")
    size = 64
    with ThreadPoolExecutor(12) as pool:
        try:
            active = [pool.submit(job, f"hold-64-queue-{i}", str(i)) for i in range(2)]
            wait_for(2, 0, 2)
            waiting = [pool.submit(job, f"wait-{i}", str(i)) for i in range(2, 12)]
            wait_for(2, 10)
            assert job("overflow", "overflow").get("busy")
            check_health()
            used = sum(p.stat().st_blocks * 512 for p in scratch.glob("*.part"))
            assert used >= 2 * size * 1024**2
        finally:
            release.touch()
        results = [completed(f) for f in active + waiting]
    assert all(r["status"] == "done" and r["transcription_provider_called"] and
               not r["cache_hit"] for r in results)
    print("phase=cache")
    cached = job("hold-64-queue-0", "0")
    assert cached["cache_hit"] and not cached["transcription_provider_called"]
    assert cached["segments"] == results[0]["segments"]
    assert not job("hold-64-queue-0", "other")["cache_hit"]
    print("phase=deadline")
    assert "time limit" in job("deadline", "late")["error"].lower()
    print("phase=disconnect")
    release.unlink()
    try:
        try:
            job("hold-1-disconnect", "lost", 1)
            raise RuntimeError("expected disconnected request")
        except (requests.exceptions.ReadTimeout, requests.exceptions.ConnectionError):
            pass
        wait_for(1, 0, 1)
        check_health()
    finally:
        release.touch()
    wait_for(0, 0, 0)
    print("phase=recovery")
    assert job("recovery", "recovery")["status"] == "done"
    wait_for(0, 0)
    assert set(scratch.iterdir()) == baseline
    check_health()
    print(json.dumps(dict(completed=12, active=2, waiting=10, overflow_rejected=True,
                          scratch_overlap_bytes=used, cache_reused=True, private_scope=True,
                          injected_deadline=True, disconnect_recovered=True, cleanup=True)))


def stamp():
    r = job("persist", "owner")
    if r.get("status") != "done" or r.get("cache_hit") != (sys.argv[1] == "verify"):
        raise RuntimeError(f"cache check status={r.get('status')} hit={r.get('cache_hit')} error={r.get('error')}")
    assert r["segments"][0]["text"] == "Lab audio."
    print("verified" if r["cache_hit"] else "seeded")


def smoke():
    check_health()
    fault = os.environ["LAB_FAULT"]
    (data / "point").write_text(fault)
    if fault == "smoke":
        print("injected smoke failure", file=sys.stderr)
        raise SystemExit(73)
    assert call("health")["concurrency"] == 2


def metrics():
    controllers = resolve_controllers(Path("/proc/self/cgroup").read_text(),
                                      Path("/proc/self/mountinfo").read_text())
    reports, differences = controller_metrics(controllers)
    fs = os.statvfs(scratch)
    size = fs.f_blocks * fs.f_frsize
    reports.append(dict(scratch_bytes=size, scratch_used_bytes=(fs.f_blocks - fs.f_bfree) * fs.f_frsize))
    for report in reports:
        print(json.dumps(report))
    if size != 2 * 1024**3:
        differences.append(f"scratch_bytes expected={2 * 1024**3} actual={size}")
    if differences:
        raise RuntimeError(", ".join(differences))


if __name__ == "__main__":
    if sys.argv[1] != "serve":
        faulthandler.dump_traceback_later(175)
        signal.alarm(180)
    {"serve": serve, "health": check_health, "workload": workload,
     "seed": stamp, "verify": stamp, "smoke": smoke, "metrics": metrics,
     "marker": lambda: print((data / "point").read_text())}[sys.argv[1]]()
