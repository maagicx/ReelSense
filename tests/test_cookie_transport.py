"""Exercise real yt-dlp transports using only a non-forwarding loopback fixture."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from yt_dlp import YoutubeDL
from yt_dlp.downloader.external import FFmpegFD
from yt_dlp.networking import Request

import access
import cookie_store
import media
import signin


def tls_context(directory):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "source.test")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(1)
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
            .sign(key, hashes.SHA256()))
    pem = directory / "fixture.pem"
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.set_alpn_protocols(["http/1.1"])
    context.load_cert_chain(pem)
    return context


def headers(sock):
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk or len(data) > 65536:
            raise ValueError("invalid fixture request")
        data += chunk
    return data.split(b"\r\n")


class Fixture(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(5)
        tunnel = headers(self.request)
        if not tunnel[0].startswith(b"CONNECT "):
            raise ValueError("expected HTTPS proxy request")
        self.request.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        with self.server.context.wrap_socket(self.request, server_side=True) as stream:
            request = headers(stream)
            path = request[0].split()[1]
            cookies = [h.split(b":", 1)[1].strip() for h in request if h.lower().startswith(b"cookie:")]
            self.server.seen.append((tunnel[0].split()[1], path, cookies))
            dest = {b"/start": b"source.test/same", b"/same": b"destination.test/end"}.get(path)
            status = b"302 Found\r\nLocation: https://" + dest if dest else b"200 OK"
            stream.sendall(b"HTTP/1.1 " + status + b"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")


class Transport(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(cookie_store.SITES, {"source.test": "tiktok", "destination.test": "itv"}))
        self.enterContext(patch.dict(os.environ, {"no_proxy": "", "NO_PROXY": ""}))
        jar = self.root / "fixture"
        self.enterContext(patch.object(media, "COOKIES_FILE", str(jar)))
        jar.write_text("".join(f".{host}.test\tTRUE\t/\tFALSE\t0\tSID\tsynthetic-{host}\n"
                               for host in ("source", "destination")))
        tenant = "11111111-1111-4111-8111-111111111111"
        oid = "22222222-2222-4222-8222-222222222222"
        self.enterContext(patch.multiple(signin, PROVIDER="entra", ENTRA_TENANT_ID=tenant))
        self.enterContext(patch.object(access, "SHARED", True))
        self.enterContext(access.caller("entra:" + oid, jar, claims=dict(tid=tenant, oid=oid)))

    def exercise(self, extract, **options):
        with patch.object(YoutubeDL, "extract_info", extract):
            media._ytdl("https://source.test/start", dict(quiet=True, **options), "fixture")

    def test_redirects(self):
        server = self.enterContext(socketserver.ThreadingTCPServer(("127.0.0.1", 0), Fixture))
        server.context = tls_context(self.root)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        def extract(ydl, target, **kwargs):
            for name in ("Urllib", "Requests", "CurlCFFI"):
                with self.subTest(handler=name):
                    server.seen = []
                    with ydl._request_director.handlers[name].send(Request(target)) as response:
                        self.assertEqual(response.status, 200)
                    self.assertEqual(server.seen, [
                        (b"source.test:443", b"/start", [b"SID=synthetic-source"]),
                        (b"source.test:443", b"/same", [b"SID=synthetic-source"]),
                        (b"destination.test:443", b"/end", [])])
            return {}

        self.exercise(extract, proxy=f"http://127.0.0.1:{server.server_address[1]}", nocheckcertificate=True)

    def test_ffmpeg_child(self):
        def child(args, **kwargs):
            # Preserve yt-dlp's actual arguments and environment at the process boundary.
            probe = ("import os,sys; assert '-i' in sys.argv; "
                     "assert '-cookies' not in sys.argv; "
                     "assert 'synthetic-' not in repr((sys.argv,dict(os.environ)))")
            return subprocess.Popen([sys.executable, "-c", probe, *args], **kwargs)

        def extract(ydl, target, **kwargs):
            self.assertEqual(ydl.cookiejar.get_cookie_header(target), "SID=synthetic-source")
            info = dict(url=target, ext="mp4", protocol="https")
            info["http_headers"] = ydl._calc_headers(info)
            self.assertNotIn("cookies", info)
            fd = FFmpegFD(ydl, ydl.params)
            return fd._call_downloader(str(self.root / "out.mp4"), info)

        with (patch("yt_dlp.downloader.external.Popen", side_effect=child) as start,
              patch("yt_dlp.downloader.external.FFmpegPostProcessor") as processor):
            processor.return_value.executable = "ffmpeg"
            processor.return_value._ffmpeg_filename_argument.side_effect = str
            with patch.object(YoutubeDL, "extract_info", extract):
                self.assertEqual(media._ytdl("https://source.test/start", {}, "fixture"), 0)
            start.assert_called_once()
