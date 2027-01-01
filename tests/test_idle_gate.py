"""Idle reservation: only an idle server answers, and it then refuses new work."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import admission
import idle_gate


class Jobs:
    count = 0

    def running(self):
        return self.count


class IdleGate(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.queue = admission.Admission(1, 1, 2)
        self.jobs = Jobs()
        self.gate = idle_gate.Gate(self.queue, self.jobs, admission.Busy)
        self.queue.slot = self.gate.slot

    async def test_reserves_only_when_idle(self):
        self.assertEqual(self.gate.request(b"probe"), b"ready")
        async with self.queue.slot("a"):
            self.assertEqual(self.gate.request(b"reserve"), b"defer")
        self.jobs.count = 1
        self.assertEqual(self.gate.request(b"reserve"), b"defer")
        self.jobs.count = 0
        self.assertEqual(self.gate.request(b"other"), b"defer")
        self.assertEqual(self.gate.until, 0)
        self.assertEqual(self.gate.request(b"reserve"), b"idle")
        self.assertEqual(self.gate.request(b"reserve"), b"defer")

    async def test_detached_work_defers(self):
        loop = asyncio.get_running_loop()
        worker = loop.create_future()
        async with self.queue.slot("a"):
            admission.track(worker)
        self.assertEqual(self.gate.users, 0)
        self.assertEqual(self.gate.request(b"reserve"), b"defer")
        worker.set_result(None)
        for _ in range(3):
            await asyncio.sleep(0)
        self.assertEqual(self.gate.request(b"reserve"), b"idle")

    async def test_reservation_refuses_then_lapses(self):
        with patch("idle_gate.time.monotonic", return_value=100.0):
            self.assertEqual(self.gate.request(b"reserve"), b"idle")
        with patch("idle_gate.time.monotonic", return_value=100.0 + idle_gate.HOLD_S - 1):
            with self.assertRaises(admission.Busy):
                async with self.queue.slot("a"):
                    pass
        self.assertFalse(self.queue.counts)
        with patch("idle_gate.time.monotonic", return_value=100.0 + idle_gate.HOLD_S):
            async with self.queue.slot("a"):
                self.assertEqual(self.queue.running, 1)
        self.assertEqual(self.gate.users, 0)

    async def test_changing_queue_counts_as_activity(self):
        class Moving:
            running = 0

            @property
            def waiting(self):
                raise RuntimeError("dictionary changed size during iteration")

        self.gate.queue = Moving()
        self.assertEqual(self.gate.request(b"reserve"), b"defer")
        self.assertEqual(self.gate.until, 0)


class Socket(unittest.TestCase):
    def test_private_socket_round_trip(self):
        queue = admission.Admission(1, 0, 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp, "gate.sock"))
            Path(path).write_text("stale")
            gate = idle_gate.install(queue, Jobs(), path)
            try:
                self.assertEqual(Path(path).stat().st_mode & 0o777, 0o600)
                self.assertEqual(idle_gate.ask("probe", path), "ready")
                self.assertEqual(idle_gate.ask("reserve", path), "idle")
                self.assertEqual(idle_gate.ask("reserve", path), "defer")
                self.assertEqual(queue.slot, gate.slot)
            finally:
                gate.listener.close()

    def test_missing_scratch_leaves_admission_alone(self):
        queue = admission.Admission(1, 0, 1)
        original = queue.slot
        self.assertIsNone(idle_gate.install(queue, Jobs(), "/nonexistent-dir/gate.sock"))
        self.assertEqual(queue.slot, original)

    def test_wiring(self):
        server = Path("server.py").read_text()
        self.assertEqual(server.count("idle_gate.install(QUEUE, JOBS)"), 1)
        docker = Path("Dockerfile").read_text()
        self.assertIn("idle_gate.py", docker)
        self.assertIn('reelsense.idle="v1"', docker)
