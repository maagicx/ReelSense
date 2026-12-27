import ast
import base64
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import package
import sys
sys.path.insert(0, str(package.root))
import inspect_lab


class Package(unittest.TestCase):
    def test_payload(self):
        output, digest = package.make()
        script = output.decode("ascii").replace("\r\n", "\n")
        binary = base64.b64decode(script.split("$payload=@'\n")[1].split("\n'@")[0])
        self.assertIn(hashlib.sha256(binary).hexdigest(), script)
        self.assertIn("reelsense.snapshot=" + digest, script)
        self.assertIn("--build-arg 'GIT_SHA='", script)
        with zipfile.ZipFile(io.BytesIO(binary)) as z:
            for name in z.namelist():
                self.assertNotIn("..", name)
                self.assertFalse(name.startswith("/"))
                if name.startswith("source/"):
                    self.assertEqual(z.read(name), (package.root/name[7:]).read_bytes())
                self.assertFalse(name.endswith((".env", ".env.auth", ".log", ".db", ".sqlite3", "cookies.txt")))
            for required in ("release.ps1","Dockerfile","entrypoint.sh","storage-init.sh","egress_guard.py"):
                self.assertIn("source/" + required, z.namelist())
            self.assertIn(b'uds="/tmp/fixture.sock"', z.read("lab.py"))
            compile(z.read("lab.py"), "lab.py", "exec")
            compile(z.read("inspect_lab.py"), "inspect_lab.py", "exec")
        for forbidden in ("--publish", "'-p'", "--privileged", "network disconnect", "prune", "--env-file", "--network host"):
            self.assertNotIn(forbidden, script)
        self.assertEqual(output, package.make()[0])

    def test_http_against_loopback(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                seen.append((self.path, self.headers.get("Host")))
                self.send_response(self.server.status)
                self.end_headers()
                self.wfile.write(self.server.body)

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            try:
                with patch.object(sys, "argv", ["inspect_lab.py", "health", "127.0.0.1"]):
                    for code, body in [(200, b"ok"), (503, b"ok"), (200, b"okay")]:
                        server.status, server.body = code, body
                        with self.subTest(code=code, body=body), redirect_stdout(io.StringIO()) as out:
                            if code == 200 and body == b"ok":
                                inspect_lab.check_http(server.server_port)
                                self.assertEqual(out.getvalue(), "HEALTH_OK\n")
                            else:
                                with self.assertRaises(AssertionError):
                                    inspect_lab.check_http(server.server_port)
                                self.assertEqual(out.getvalue(), "")
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(seen, [("/healthz", "localhost:8010")] * 3)

    def test_helper_namespace_collisions(self):
        helpers = {"lab.py": package.workload(), "inspect_lab.py": Path(inspect_lab.__file__).read_bytes(),
                   "probe.py": (package.root / "tests/egress/probe.py").read_bytes()}
        for name, source in helpers.items():
            tree = ast.parse(source)
            imported = {alias.asname or alias.name.split(".")[0]
                        for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
                        for alias in node.names}
            defined = {node.name for node in tree.body
                       if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
            self.assertFalse(imported & defined, (name, imported & defined))

    def test_routes(self):
        data = "10.0.0.0/8\nfd00::/8\n0.0.0.0/0\n8.8.8.8/32\n2606:4700::/32\n192.168.0.0/16"
        with patch.object(Path, "read_text", return_value=data), patch("builtins.print") as output:
            inspect_lab.routes()
        self.assertEqual(output.call_args.args[0], '{"total": 6, "review": [3, 4]}')
