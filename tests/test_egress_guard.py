"""Offline checks for the real startup guard and both deployment paths."""
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import egress_guard as guard
from egress import probe


class GuardTests(unittest.TestCase):
    def test_policy_tracks_pilot_without_fixture_bypass(self):
        rules = guard.policy()
        self.assertEqual((guard.V4, guard.V6), (probe.V4, probe.V6))
        self.assertNotIn(probe.BENCH, rules)
        self.assertNotIn("flush", rules)
        self.assertIn("create table inet reelsense", rules)
        self.assertIn("priority -150; policy drop;", rules)
        self.assertIn("ct direction reply ct state established accept", rules)
        self.assertEqual(rules.count("127.0.0.11"), 2)
        self.assertEqual(rules.count("8010"), 1)
        self.assertIn("meta skuid 65534 ip daddr 127.0.0.1 tcp dport 8010 accept", rules)
        for line in ("ip daddr {", "ip6 daddr !=", "ip6 daddr {", 'oifname "lo"'):
            self.assertLess(rules.index(line), rules.index("tcp dport { 80, 443 }"))

    def test_extra_networks_only_deny(self):
        rules = guard.policy("8.8.8.0/24, 2606:4700::/32")
        for rule in ("ip daddr 8.8.8.0/24", "ip6 daddr 2606:4700::/32"):
            self.assertIn(rule + " counter name denied reject", rules)
        self.assertEqual(guard.policy().count("accept"), rules.count("accept"))
        for invalid in ("8.8.8.8/24", "bad", "10.0.0.0/8,", "::%foo", "1.1.1.1\naccept", " "*4097):
            with self.assertRaises(ValueError):
                guard.policy(invalid)

    def test_install_failure_is_fatal(self):
        with patch.object(guard.sys, "argv", ["egress_guard.py", "install"]), \
                patch.object(guard.os, "getppid", return_value=42), patch.object(guard, "install") as load:
            with self.assertRaises(RuntimeError):
                guard.main()
            load.assert_not_called()
        with patch.dict(os.environ, REELSENSE_DENY_CIDRS=""), patch.object(
                subprocess, "run", side_effect=subprocess.CalledProcessError(1, "nft")) as invoke:
            with self.assertRaises(subprocess.CalledProcessError):
                guard.install()
            invoke.assert_called_once_with(["/usr/sbin/nft", "-f", "-"], input=guard.policy().encode(),
                                           stderr=subprocess.DEVNULL, check=True, timeout=10)

    def test_privilege_checks(self):
        status = "Uid: 10001 10001 10001 10001\nNoNewPrivs: 1\n"
        status += "".join(f"Cap{name}: 0\n" for name in ("Bnd", "Eff", "Prm", "Inh", "Amb"))
        guard.verify_process(status)
        for field in ("CapBnd", "CapEff", "CapPrm", "CapInh", "CapAmb", "Uid", "NoNewPrivs"):
            with self.assertRaises(RuntimeError):
                guard.verify_process(status.replace(field + ": ", field + ": 2"))

    def test_canary_requires_explicit_denial(self):
        with patch.object(guard, "verify_process"), patch.object(Path, "read_text"), \
                patch.object(guard.socket, "socket") as sock:
            send = sock.return_value.__enter__.return_value.sendto
            with self.assertRaises(RuntimeError):
                guard.verify()
            send.side_effect = PermissionError()
            guard.verify()
            send.side_effect = OSError()
            with self.assertRaises(OSError):
                guard.verify()

    def test_launcher_parity(self):
        entry = Path("entrypoint.sh").read_text()
        self.assertLess(entry.index("egress_guard.py install"), entry.index("--bounding-set=-net_admin"))
        self.assertLess(entry.index("--bounding-set=-net_admin"), entry.index("storage-init.sh"))
        storage = Path("storage-init.sh").read_text()
        self.assertLess(storage.index("--bounding-set=-all"), storage.index("/usr/bin/tini"))
        self.assertIn("egress_guard.py start", storage)
        compose = Path("docker-compose.yml").read_text().split("\n  cloudflared:")[0]
        launcher = Path("release.ps1").read_text()
        for cap in ("NET_ADMIN", "SETPCAP", "SETUID", "SETGID", "CHOWN", "DAC_OVERRIDE", "FOWNER"):
            self.assertIn(cap, compose)
            self.assertIn(cap, launcher)
        self.assertIn("--reuid=65534", compose)
        self.assertIn("cap_drop: [ALL]", compose)
        self.assertNotIn("init: true", compose)
        self.assertNotIn("'--init'", launcher)
        self.assertIn("!storage-init.sh", Path(".dockerignore").read_text())
        for file in ("entrypoint.sh", "storage-init.sh"):
            subprocess.run(["sh", "-n", file], check=True)
