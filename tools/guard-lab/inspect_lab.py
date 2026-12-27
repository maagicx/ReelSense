"""Disposable Docker-only checks. No credentials, no host discovery requests."""
from contextlib import closing
import http.client
import ipaddress
import json
import os
from pathlib import Path
import socket
import sys
import threading

import egress_guard as guard


def routes():
    denied = [ipaddress.ip_network(n) for n in (guard.V4 + "," + guard.V6).split(",")]
    public6 = ipaddress.ip_network("2000::/3")
    review = []
    rows = Path("/tmp/lab-routes").read_text(encoding="ascii").splitlines()
    for i, row in enumerate(rows):
        net = ipaddress.ip_network(row, strict=False)
        if net.prefixlen == 0:
            continue
        if net.version == 6 and not net.overlaps(public6):
            continue
        if any(net.version == block.version and net.subnet_of(block) for block in denied):
            continue
        review.append(i)
    print(json.dumps(dict(total=len(rows), review=review)))


def process():
    guard.verify()
    children = []
    for proc in Path("/proc").glob("[0-9]*/status"):
        try:
            status = proc.read_text()
        except FileNotFoundError:
            continue
        if any(line.startswith("PPid:") and line.split()[1] == "1" for line in status.splitlines()):
            children.append(proc.parent.name)
    assert Path("/proc/1/comm").read_text().strip() == "tini" and children
    assert any(b"server.py" in Path(f"/proc/{pid}/cmdline").read_bytes() for pid in children)
    for pid in children:
        guard.verify_process(Path(f"/proc/{pid}/status").read_text())
    assert os.getuid() == 10001 and Path("/data").stat().st_uid == 10001
    marker = Path("/data/storage-proof")
    if sys.argv[2] == "seed":
        marker.write_text(sys.argv[3])
    assert marker.stat().st_uid == 10001 and marker.read_text() == sys.argv[3]
    print("UID10001_STORAGE_PID1_APP_OK")


def check_http(port=8010):
    with closing(http.client.HTTPConnection(sys.argv[2], port, timeout=4)) as conn:
        conn.request("GET", "/healthz", headers={"Host": "localhost:8010"})
        r = conn.getresponse()
        assert r.status == 200 and r.read(3) == b"ok"
    print("HEALTH_OK")


def sink():
    def receive(s):
        while True:
            stream, _ = s.accept()
            with stream:
                stream.settimeout(4)
                try:
                    data = stream.recv(32)
                    print("CONTROL" if data == b"control" else "UNEXPECTED_HIT", flush=True)
                    stream.sendall(b"received")
                except OSError:
                    print("UNEXPECTED_HIT", flush=True)
    for af, addr in ((socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::")):
        s = socket.socket(af)
        if af == socket.AF_INET6:
            s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        s.bind((addr, 443))
        s.listen()
        threading.Thread(target=receive, args=(s,), daemon=True).start()
    print("SINK_READY", flush=True)
    threading.Event().wait()


def connection():
    ip = ipaddress.ip_address(sys.argv[2])
    assert ip.is_private and not ip.is_loopback
    with socket.socket(socket.AF_INET6 if ip.version == 6 else socket.AF_INET) as s:
        s.settimeout(2)
        if sys.argv[1] == "control":
            s.connect((str(ip), 443))
            s.sendall(b"control")
            assert s.recv(16) == b"received"
        else:
            try:
                s.connect((str(ip), 443))
            except OSError:
                return
            raise RuntimeError("private connection succeeded")


if __name__ == "__main__":
    assert __debug__ and Path("/.dockerenv").exists()
    {"routes": routes, "process": process, "health": check_http, "sink": sink,
     "control": connection, "deny": connection}[sys.argv[1]]()
