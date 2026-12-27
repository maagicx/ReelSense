"""Synthetic proc and controller mounts for the Desktop verification scripts."""
import os
from pathlib import Path
import tempfile
import unittest

from desktop.cgroup_metrics import controller_metrics, resolve_controllers


class DesktopMetrics(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="lab mount ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.mounts = []
        self.members = ["0::/docker/id"]

    def mount(self, names="", root="/", leaf="docker/id"):
        target = self.root / (names or "unified")
        folder = target / leaf
        folder.mkdir(parents=True)
        escaped = str(target).replace(" ", r"\040")
        fs = "cgroup" if names else "cgroup2"
        self.mounts.append(f"12 1 0:3 {root} {escaped} ro shared:2 - {fs} none rw,{names}")
        if names:
            self.members.append(f"{len(self.mounts)}:{names}:/docker/id")
        return folder

    def resolve(self):
        return resolve_controllers("\n".join(self.members), "\n".join(self.mounts))

    def metrics(self):
        panels, errors = controller_metrics(self.resolve())
        return {key: value for panel in panels for key, value in panel.items()}, errors

    def unified(self):
        folder = self.mount()
        for key, value in {"memory.max": 6 << 30, "memory.events": "oom 0\noom_kill 0\nmax 0",
                           "cpu.max": "400000 100000", "pids.max": 256, "pids.current": 6,
                           "pids.events": "max 0"}.items():
            (folder / key).write_text(str(value))
        return folder

    def legacy(self):
        self.unified()
        mem = self.mount("memory", "/docker/id", "")
        cpu = self.mount("cpu,cpuacct")
        pids = self.mount("pids", "/docker", "id")
        for key, value in {"limit_in_bytes": 6 << 30, "usage_in_bytes": 100,
                           "max_usage_in_bytes": 200, "failcnt": 0,
                           "oom_control": "oom_kill_disable 1\nunder_oom 0\noom_kill 0"}.items():
            (mem / ("memory." + key)).write_text(str(value))
        (cpu / "cpu.cfs_quota_us").write_text("200000")
        (cpu / "cpu.cfs_period_us").write_text("50000")
        (pids / "pids.max").write_text("256")
        (pids / "pids.current").write_text("7")
        (pids / "pids.events").write_text("max 0")
        return mem, cpu, pids

    def test_v1_hybrid_and_mount_roots(self):
        self.legacy()
        data, errors = self.metrics()
        self.assertEqual((errors, data["review"]), ([], []))
        self.assertEqual(set(data["controllers"].values()), {"v1"})
        self.assertEqual((data["memory.current"], data["memory.peak"]), (100, 200))
        self.assertEqual((data["pids.current"], data["cpu_period_us"]), (7, 50000))
        self.assertIsNone(data["pids.peak"])

    def test_v1_pressure_and_absent_counters(self):
        mem, _, pids = self.legacy()
        (mem / "memory.failcnt").write_text("9")
        (mem / "memory.oom_control").write_text("under_oom 0\noom_kill_disable 1")
        (pids / "pids.events").unlink()
        data, errors = self.metrics()
        self.assertFalse(errors)
        for key in ("memory.oom_control.oom_kill", "pids.events.max"):
            self.assertIsNone(data[key])
            self.assertIn(key, data["review"])
        self.assertIn("memory.failcnt", data["review"])
        self.assertNotIn("memory.events.oom", data)

    def test_v1_kill_pressure_state_and_limits(self):
        mem, cpu, pids = self.legacy()
        (mem / "memory.oom_control").write_text("under_oom 1\noom_kill 2")
        (cpu / "cpu.cfs_quota_us").write_text("-1")
        (pids / "pids.max").write_text("128")
        data, errors = self.metrics()
        self.assertEqual(data["cpu_cores"], "max")
        self.assertEqual(len(errors), 4)

    def test_v2_nested_and_missing_events(self):
        folder = self.unified()
        data, errors = self.metrics()
        self.assertEqual((errors, data["review"]), ([], []))
        self.assertIsNone(data["memory.peak"])
        (folder / "memory.events").write_text("oom bad\noom_kill 1")
        (folder / "pids.events").write_text("max 3")
        (folder / "memory.max").unlink()
        (folder / "cpu.max").write_text("max 100000")
        data, errors = self.metrics()
        self.assertEqual(data["review"], ["memory.events.oom"])
        self.assertEqual(len(errors), 4)

    def test_split_hierarchies(self):
        self.unified()
        self.mount("pids")
        data, errors = self.metrics()
        self.assertEqual(data["controllers"], dict(memory="v2", cpu="v2", pids="v1"))
        self.assertTrue(errors)
        self.assertIsNone(data["pids.max"])

    def test_rebased_leaf_requires_pid_evidence(self):
        folder = self.mount(root="/other", leaf="")
        (folder / "cgroup.procs").write_text("0")
        with self.assertRaisesRegex(RuntimeError, "no matching"):
            self.resolve()
        (folder / "cgroup.procs").write_text(str(os.getpid()))
        self.assertEqual(self.resolve()["cpu"], ("v2", folder))
