"""Exercise production rules only inside an isolated, unmapped Linux network."""
import os
from pathlib import Path
import socket
import subprocess
import sys

import probe

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import egress_guard as guard

if __name__ == "__main__":
    probe.check(set(socket.if_nameindex()) == {(1, "lo")} and
                Path("/proc/self/uid_map").read_text().split()[-1] == "1" and
                os.environ.get("RS_PRIVATE_LAB") == "1", "private user and network namespaces required")
    probe.run("ip", "link", "set", "lo", "up")
    # All addresses exist only on this private loopback, including the synthetic VPN route.
    targets = [(host, 443) for host in probe.TARGETS]
    targets.extend([("127.0.0.1", 8010), ("8.8.8.8", 443), ("2606:4700::1", 80)])
    sinks = []
    for host, port in targets:
        if host.startswith("::ffff:"):
            continue
        if host not in ("127.0.0.1", "::1"):
            probe.run("ip", "addr", "add", host + ("/128" if ":" in host else "/32"), "dev", "lo")
        sink = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
        sink.bind((host, port))
        sink.listen()
        sink.settimeout(1)
        sinks.append(sink)
        probe.connect(host, port)
        sink.accept()[0].close()

    os.environ["REELSENSE_DENY_CIDRS"] = "8.8.8.0/24,2606:4700::/32"
    guard.install()
    try:
        guard.install()
    except subprocess.CalledProcessError:
        pass
    else:
        raise AssertionError("unexpected existing table accepted")

    def count():
        rows = probe.json.loads(probe.run("nft", "-j", "list", "counter", "inet", "reelsense", "denied"))
        return next(r["counter"]["packets"] for r in rows["nftables"] if "counter" in r)

    for host, port in targets:
        before = count()
        probe.denied(host, port)
        probe.check(count() > before, "missing counter")
    probe.check(not probe.select.select(sinks, [], [], .2)[0], "private connection")
    with socket.socket(type=socket.SOCK_DGRAM) as udp:
        try:
            udp.sendto(b"", ("127.0.0.1", 65534))
        except PermissionError:
            pass
        else:
            raise AssertionError("missing UDP denial")
    print("Integrated nftables controls passed", len(targets))
