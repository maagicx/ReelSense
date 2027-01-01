"""Cross-check Windows entry points and the independent Compose installation."""
from pathlib import Path
import re
import unittest


class NetworkLaunchers(unittest.TestCase):
    def test_shared_launcher(self):
        # One Windows entry point. Wrapper scripts could bypass its checks.
        self.assertEqual(list(Path(".").glob("*.bat")) + list(Path(".").glob("*.cmd")), [])
        launcher = Path("release.ps1").read_text()
        for mode in ("Run", "Update", "Deploy", "Migrate", "RestoreShared", "Tunnel"):
            self.assertIn("'" + mode + "'", launcher.splitlines()[1])

    def test_supervised_service_is_refused(self):
        launcher = Path("release.ps1").read_text()
        check = launcher.index("if (Test-Managed $old $previous) { throw")
        for step in ("Invoke-Engine tag $previous", "docker @build", "Invoke-Engine @create",
                     "Invoke-Engine stop $old", "Invoke-Engine rename $old"):
            self.assertGreater(launcher.index(step), check)
        self.assertIn("'reelsense.weekly','reelsense.managed'", launcher)
        self.assertNotRegex(launcher, r"(?i)\[switch\]\$(Force|AllowManaged)")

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
