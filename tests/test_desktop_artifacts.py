"""Validate transfer artifacts without invoking Docker."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class DesktopArtifacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([sys.executable, 'tests/desktop/package.py', folder], check=True)
            cls.scripts = {f.stem: f.read_text(encoding="ascii") for f in Path(folder).glob("*.ps1")}

    def test_isolation(self):
        self.assertEqual(set(self.scripts), {"ReelSense-Rollback", "ReelSense-Workload"})
        for script in self.scripts.values():
            self.assertIn("Start diagnostics-v3", script)
            self.assertNotIn("from cgroup_metrics import", script)
            self.assertIn(Path("tests/desktop/cgroup_metrics.py").read_text(), script)
            compile(script.split("$program = @'\n")[1].split("\n'@")[0], "lab.py", "exec")
            for forbidden in ("--publish", "'-p'", "volume prune", "--env-file", "network disconnect",
                              "reelsense-tunnel", "transcribe-mcp-data", "transcribe-mcp-auth-data"):
                self.assertNotIn(forbidden, script)
            self.assertEqual([s.strip() for s in script.splitlines() if "reelsense-server" in s],
                             ["$base = Invoke-Engine container inspect --format '{{.Image}}' reelsense-server-auth"])
            for marker in ("network create --internal", "--pull=never", "'CONCURRENCY=2'",
                           "host=\"127.0.0.1\"", 'label=$owner', 'Clear-Lab', 'memory.events'):
                self.assertIn(marker, script)

    def test_release_sequence_and_faults(self):
        rollback = self.scripts["ReelSense-Rollback"]
        self.assertIn("'preflight','health','smoke','success'", rollback)
        self.assertNotIn("Invoke-Engine stop", self.scripts["ReelSense-Workload"])
        start = rollback.index('function Switch-Lab')
        for operation in ("Invoke-Engine @probe", "Invoke-Engine @create", "Invoke-Engine stop $old",
                          "Wait-Healthy $new", "Invoke-Client $new smoke", "Invoke-Engine rm -f $new",
                          "Wait-Healthy $old", "Invoke-Engine tag $previous $image"):
            start = rollback.index(operation, start) + len(operation)
