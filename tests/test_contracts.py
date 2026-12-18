import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


class Contracts(unittest.TestCase):
    def test_discovery_and_results(self):
        root = Path(__file__).resolve().parents[1]
        output = subprocess.check_output(
            [sys.executable, "tests/contracts.py"], cwd=root, timeout=30,
            env={**os.environ, "PYTHONPATH": str(root), "MAX_JOBS_PER_HOUR": "20"})
        self.assertEqual(json.loads(output), json.loads((root / "tests/contracts.json").read_bytes()))
