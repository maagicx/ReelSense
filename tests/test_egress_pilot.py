"""Offline structural guards for the disposable SEC-01 pilot only."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from egress.probe import policy


class Pilot(unittest.TestCase):
    def test_no_fixture_exception_on_public_path(self):
        self.assertIn('oifname "lo" ip daddr 198.51.100.23', policy(True))
        self.assertNotIn("198.51.100.23", policy())
        self.assertIn("policy drop", policy())
        self.assertLess(policy().index("ip6 daddr !="), policy().index("tcp dport { 80, 443 }"))
        self.assertIn("ct direction reply", policy())

    def test_standalone_transfer(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "pilot.ps1"
            subprocess.run([sys.executable, "tests/egress/package.py", str(target)], check=True)
            script = target.read_text(encoding="ascii")
        program = script.split("$program = @'\n")[1].split("\n'@")[0]
        compile(program, "pilot.py", "exec")
        self.assertEqual(program.strip(), Path("tests/egress/probe.py").read_text().strip())
        for flag in ("--privileged", "docker.sock", "--env-file", "--publish", "--volume", "prune",
                     "Engine stop", "Engine restart", "--network host", "--network container:"):
            self.assertNotIn(flag, script)
        self.assertEqual(script.count("Exercise offline"), 2)
        self.assertLess(script.index("Exercise fault"), script.index("Exercise offline"))
        self.assertLess(script.rindex("Exercise offline"), script.index("Engine network create"))
        self.assertIn('Engine ps -aq --no-trunc --filter "label=$owner"', script)
