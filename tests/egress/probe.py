"""Disposable pilot only. No ReelSense configuration or credentials."""
import concurrent.futures
import http.client
import ipaddress
import json
import os
from pathlib import Path
import resource
import select
import socket
import statistics
import struct
import subprocess
import sys
import time

V4 = "0.0.0.0/8,10.0.0.0/8,100.64.0.0/10,127.0.0.0/8,169.254.0.0/16,172.16.0.0/12,192.0.0.0/24,192.0.2.0/24,192.31.196.0/24,192.52.193.0/24,192.88.99.0/24,192.168.0.0/16,192.175.48.0/24,198.18.0.0/15,198.51.100.0/24,203.0.113.0/24,224.0.0.0/3"
V6 = "2001::/23,2001:db8::/32,2002::/16,2620:4f:8000::/48,3fff::/20"
TARGETS = ["127.0.0.1", "10.10.10.10", "172.16.0.2", "192.168.5.1",
           "169.254.169.254", "100.64.0.1", "192.0.2.8", "198.18.1.1", "240.0.0.2",
           "::1", "fd00::12", "2001:db8::2", "2002::1", "64:ff9b::a00:1",
           "3fff::1", "::ffff:10.10.10.10"]
BENCH = "198.51.100.23"


def policy(lab=False):
    # Before Docker's DNS port translation, after connection tracking.
    special = 'oifname "lo" ip daddr 198.51.100.23 tcp dport 8080 accept' if lab else ""
    return f"""table inet rs_pilot {{
 counter denied {{ }}
 chain output {{
  type filter hook output priority -150; policy drop;
  ct direction reply ct state established accept
  ip daddr 127.0.0.11 udp dport 53 accept
  ip daddr 127.0.0.11 tcp dport 53 accept
  ip6 hoplimit 255 icmpv6 type {{ nd-neighbor-solicit, nd-neighbor-advert }} accept
  {special}
  ip daddr {{ {V4} }} counter name denied reject
  ip6 daddr != 2000::/3 counter name denied reject
  ip6 daddr {{ {V6} }} counter name denied reject
  oifname "lo" reject
  tcp dport {{ 80, 443 }} accept
  counter name denied reject
 }}
}}"""


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(*args, **kw):
    return subprocess.run(args, check=True, capture_output=True, timeout=15, **kw).stdout


def install(lab, fault):
    rules = policy(lab)
    if fault:
        rules += "\ninvalid syntax"
    try:
        run("nft", "-f", "-", input=rules.encode())
    except subprocess.CalledProcessError as err:
        if not fault:
            print(err.stderr.decode()[:800])
        if fault:
            check(b"rs_pilot" not in run("nft", "list", "tables"), "partial install")
            print("EXPECTED_REFUSAL", flush=True)
            sys.exit(42)
        raise
    chain = json.loads(run("nft", "-j", "list", "chain", "inet", "rs_pilot", "output"))["nftables"]
    check(any(c.get("chain", {}).get("policy") == "drop" for c in chain), "policy missing")
    check(not fault, "fault accepted")


def drop_args(uid):
    return ["setpriv", "--reuid=" + str(uid), "--regid=" + str(uid),
            "--keep-groups" if not uid else "--clear-groups",
            "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all",
            "--no-new-privs", sys.executable, "-Bu", __file__]


def verify_drop(uid):
    for status in (Path("/proc/self/status").read_text(), run("cat", "/proc/self/status").decode()):
        fields = dict(line.split(":", 1) for line in status.splitlines() if ":" in line)
        check(int(fields["Uid"].split()[1]) == uid and int(fields["NoNewPrivs"]) == 1, "uid or NNP")
        check(all(int(fields[k], 16) == 0 for k in ("CapBnd", "CapEff", "CapPrm", "CapInh", "CapAmb")), "caps")
    check(subprocess.run(["nft", "list", "tables"], capture_output=True).returncode != 0, "net admin retained")
    print("privilege checks passed uid", uid)


def connect(host, port):
    s = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
    s.settimeout(.2)
    try:
        s.connect((host, port))
    finally:
        s.close()


def denied(host, port):
    try:
        connect(host, port)
    except OSError as exc:
        check(isinstance(exc, TimeoutError) or exc.errno in (1, 13, 111, 101, 113), "unexpected deny result")
        return
    raise RuntimeError("forbidden connection succeeded")


def count():
    rows = json.loads(run("nft", "-j", "list", "counter", "inet", "rs_pilot", "denied"))["nftables"]
    return next(row["counter"]["packets"] for row in rows if "counter" in row)


def fixture(uid):
    check(set(socket.if_nameindex()) == {(1, "lo")}, "requires isolated loopback")
    run("ip", "link", "set", "lo", "up")
    if b"::1/128" not in run("ip", "-6", "addr", "show", "dev", "lo"):
        run("ip", "-6", "addr", "add", "::1/128", "dev", "lo")
    for host in TARGETS[1:-1] + [BENCH]:
        if host != "::1":
            run("ip", "addr", "add", host + ("/128" if ":" in host else "/32"), "dev", "lo")
    listeners = []
    tests = [(h, 443) for h in TARGETS] + [("10.10.10.10", 53), ("fd00::12", 53)]
    for host, port in tests:
        if not host.startswith("::ffff:"):
            sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((host, port))
            sock.listen()
            sock.settimeout(2)
            listeners.append(sock)
        connect(host, port)
        ready = select.select(listeners, [], [], 1)[0]
        check(len(ready) == 1, "positive control")
        ready[0].accept()[0].close()
    udp = []
    for host in ("10.10.10.10", "fd00::12"):
        sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind((host, 53))
        udp.append(sock)
        udp_test(sock, False)

    def measure():
        subprocess.run(drop_args(uid) + ["bench", str(uid)], check=True, timeout=40)
    print("baseline")
    measure()
    install(True, False)
    dns_change()
    for sock in udp:
        udp_test(sock, True)
    for host, port in tests:
        before = count()
        denied(host, port)
        check(count() > before, "missing denial counter")
    print("filtered")
    measure()
    before = count()
    subprocess.run(drop_args(uid) + ["downstream", str(uid)], check=True, timeout=20)
    check(count() >= before + 2, "missing downstream drops")
    subprocess.run(drop_args(uid) + ["repeat", str(uid)], check=True, timeout=20)
    check(not select.select(listeners, [], [], .2)[0], "sink reached")
    print("OFFLINE_OK controls=%d counter=%d hits=0" % (len(tests), count()))


def bench():
    payload = bytes(65536)
    def send():
        with listener.accept()[0] as s:
            for _ in range(128):
                s.sendall(payload)
    def receive():
        with socket.create_connection((BENCH, 8080), 4) as s:
            size = 0
            while chunk := s.recv(65536):
                size += len(chunk)
            check(size == 8 << 20, "transfer truncated")
    samples = []
    with socket.socket() as listener, concurrent.futures.ThreadPoolExecutor(4) as pool:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((BENCH, 8080))
        listener.listen()
        listener.settimeout(5)
        start = time.process_time()
        for _ in range(11):
            now = time.perf_counter()
            tasks = [pool.submit(fn) for fn in (send, send, receive, receive)]
            for task in tasks:
                task.result()
            samples.append((time.perf_counter() - now) * 1000)
    median = statistics.median(samples[1:])
    print(json.dumps(dict(median_ms=round(median, 3), mib_s=round(16000 / median, 1),
                          cpu_ms=round((time.process_time()-start)*1000, 2),
                          rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))


def docker_dns(tcp, fixture=False):
    name = b"\x03www\x07youtube\x03com\x00"
    if fixture:
        name = b"\x05pilot\x04test\x00"
    query = struct.pack("!6H", 1123, 256, 1, 0, 0, 0) + name + struct.pack("!HH", 1, 1)
    with socket.socket(type=socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as s:
        s.settimeout(6)
        s.connect(("127.0.0.11", 53))
        if tcp:
            s.sendall(struct.pack("!H", len(query)) + query)
            size = struct.unpack("!H", s.recv(2, socket.MSG_WAITALL))[0]
            answer = s.recv(size, socket.MSG_WAITALL)
        else:
            s.send(query)
            answer = s.recv(4096)
        tx, flags, _, count_a, _, _ = struct.unpack("!6H", answer[:12])
        check(tx == 1123 and flags & 32768 and not flags & 15 and count_a, "DNS response")
        if fixture:
            return socket.inet_ntoa(answer[-4:])


def public():
    # No provider credentials, proxy variables, redirects or user URLs.
    for key in list(os.environ):
        if key.lower().endswith("_proxy"):
            del os.environ[key]
    for tcp in (False, True):
        docker_dns(tcp)
    print("DNS_OK UDP TCP")
    for host, path in [("login.microsoftonline.com", "/common/v2.0/.well-known/openid-configuration"),
                       ("api.deepgram.com", "/"), ("api.voyageai.com", "/")]:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        check(addresses and all(ipaddress.ip_address(a[4][0]).is_global for a in addresses), "DNS scope")
        conn = http.client.HTTPSConnection(host, timeout=10)
        conn.request("GET", path)
        response = conn.getresponse()
        print("TLS", host, response.status)
        check(response.status == 200 if path != "/" else 200 <= response.status < 500, "API endpoint")
        conn.close()
    cmd = ["yt-dlp", "--ignore-config", "--no-playlist", "--no-cache-dir", "--no-progress",
           "--retries", "0", "--extractor-retries", "0", "--socket-timeout", "10",
           "--max-filesize", "16M", "-f", "worst[ext=mp4]/worstvideo[ext=mp4]/worstvideo/worst", "-o", "/tmp/video.mp4",
           "https://www.youtube.com/watch?v=jNQXAC9IVRw"]
    proc = subprocess.run(cmd, timeout=100, capture_output=True)
    if proc.returncode:
        for clue in ("challenge", "JavaScript", "n solver", "signature", "SABR", "PO Token", "Only images", "bot", "403", "429", "timeout", "Permission denied", "Read-only"):
            if clue.encode() in proc.stderr:
                print("extractor diagnostic", clue)
        reason = next((s for s in ("HTTP Error 403", "HTTP Error 429", "Sign in", "timed out",
                                    "Unable to download", "Requested format", "challenge")
                       if s.encode() in proc.stderr), "extractor")
        raise RuntimeError("public media failed " + reason)
    size = Path("/tmp/video.mp4").stat().st_size
    check(0 < size <= 16 << 20, "media size")
    run("ffmpeg", "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file",
        "-i", "/tmp/video.mp4", "-frames:v", "1", "-f", "null", "-")
    print("PUBLIC_OK bytes", size)


def udp_test(s, blocked):
    host = s.getsockname()
    with socket.socket(s.family, socket.SOCK_DGRAM) as client:
        before = count() if blocked else None
        try:
            client.sendto(b"fixture", host)
        except PermissionError:
            check(blocked, "positive control failed")
        ready = select.select([s], [], [], .1)[0]
        if blocked:
            check(not ready and count() > before, "DNS datagram escaped or missing counter")
        else:
            check(ready and s.recv(64) == b"fixture", "DNS positive control")


def dns_change():
    import threading
    # Simulated embedded resolver in an empty network. Never bind Docker's live resolver.
    def answer(server, tcp):
        if tcp:
            stream = server.accept()[0]
            stream.settimeout(3)
            size = struct.unpack("!H", stream.recv(2, socket.MSG_WAITALL))[0]
            query = stream.recv(size, socket.MSG_WAITALL)
        else:
            query, addr = server.recvfrom(512)
        packet = (query[:2] + struct.pack("!5H", 0x8180, 1, 1, 0, 0) + query[12:] +
                  struct.pack("!HHHIH", 0xc00c, 1, 1, 0, 4) +
                  socket.inet_aton("10.10.10.10" if tcp else BENCH))
        if tcp:
            stream.sendall(struct.pack("!H", len(packet)) + packet)
            stream.close()
        else:
            server.sendto(packet, addr)
    for tcp in (False, True):
        with socket.socket(type=socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.11", 53))
            s.settimeout(5)
            if tcp:
                s.listen()
            server = threading.Thread(target=answer, args=(s, tcp), daemon=True)
            server.start()
            addr = docker_dns(tcp, True)
            server.join(5)
            check(addr == ("10.10.10.10" if tcp else BENCH), "DNS fixture")
            if tcp:
                before = count()
                denied(addr, 443)
                check(count() > before, "private answer not filtered")
    print("DNS_CHANGE_OK")


def downstream():
    # Controlled redirect, playlist and segment retrieval in a loopback-only namespace.
    import threading
    import urllib.request
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/start":
                self.send_response(302)
                self.send_header("Location", "http://10.10.10.10:443/private")
                self.end_headers()
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nhttp://10.10.10.10:443/file.ts\n#EXT-X-ENDLIST\n")

    with HTTPServer((BENCH, 8080), Handler) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        start = f"http://{BENCH}:8080"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            opener.open(start + "/start", timeout=1)
        except OSError:
            pass
        else:
            raise RuntimeError("redirect succeeded")
        child = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-protocol_whitelist",
                                "http,tcp", "-rw_timeout", "1000000", "-i", start + "/playlist.m3u8",
                                "-f", "null", "-"], capture_output=True, timeout=10,
                               env={"PATH": os.environ["PATH"]})
        check(child.returncode and b"10.10.10.10" in child.stderr, "HLS downstream not attempted")
        srv.shutdown()


def main(mode):
    if mode in ("bench", "repeat", "public", "downstream"):
        verify_drop(int(sys.argv[2]))
        if mode == "bench":
            bench()
        elif mode == "downstream":
            downstream()
        elif mode == "repeat":
            for host in TARGETS:
                denied(host, 443)
        else:
            public()
        return
    local = os.environ.get("RS_PRIVATE_LAB") == "1"
    uid = 0 if local else 10001
    if local:
        check(mode in ("offline", "fault") and set(socket.if_nameindex()) == {(1, "lo")}
              and Path("/proc/self/uid_map").read_text().split()[-1] == "1", "private user namespace required")
    else:
        check(os.getpid() == 1 and Path("/.dockerenv").exists(), "disposable Docker PID 1 required")
    if mode == "offline":
        fixture(uid)
        return
    check(mode in ("fault", "online"), "invalid mode")
    install(False, mode == "fault")
    args = drop_args(uid) + ["public", str(uid)]
    os.execvp(args[0], args)

if __name__ == "__main__":
    main(sys.argv[1])
