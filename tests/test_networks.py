"""Cross-check Windows entry points and the independent Compose installation."""
from pathlib import Path
import re
import unittest


class NetworkLaunchers(unittest.TestCase):
    def test_shared_launcher(self):
        for file, mode in [("run.bat", "Run"), ("deploy.bat", "Deploy"),
                           ("update.bat", "Update"), ("tunnel.bat", "Tunnel")]:
            script = Path(file).read_text()
            self.assertIn("release.ps1 -Mode " + mode, script)
            self.assertNotRegex(script, r"docker (network|rm|create|run) ")
            self.assertNotIn("RestoreShared", script)
        self.assertNotIn("TOKEN", Path("tunnel.bat").read_text())

    def test_compose_project_stays_independent(self):
        compose = Path("docker-compose.yml").read_text()
        self.assertNotRegex(compose, r"(?m)^\s*(networks|network_mode|external):")
        self.assertIn("reelsense-data:/data", compose)
        self.assertIn('profiles: ["tunnel"]', compose)
        pin = re.search(r"cloudflare/cloudflared:[\d.]+", compose).group()
        self.assertIn(pin, Path("release.ps1").read_text())

    def test_bridge_defaults_are_opt_in_for_existing_installs(self):
        example = Path(".env.example").read_text()
        self.assertNotRegex(example, r"(?m)^REELSENSE_NETWORK=")
        for suffix in ("prod", "staging"):
            self.assertIn("# REELSENSE_NETWORK=reelsense-" + suffix, example)
        launcher = Path("release.ps1").read_text()
        self.assertNotIn("network disconnect", launcher)
        self.assertNotIn("network rm", launcher)
        self.assertIn("'--network',$bridge", launcher)
