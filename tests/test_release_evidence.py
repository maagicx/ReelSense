import asyncio
import errno
import json
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import retention_probe


class Retention(unittest.TestCase):
    def test_noncreating(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home, "missing.sqlite")
            with self.assertRaises(FileNotFoundError):
                retention_probe.inspect_cache(path, time.time() - 1)
            self.assertFalse(path.exists())

    def test_read_only_predeployment_evidence(self):
        now = time.time()
        segments = [{"start": 0, "end": 1, "text": "private-marker"}]
        with tempfile.TemporaryDirectory() as home:
            path = Path(home, "test #1.sqlite")
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE transcripts (key TEXT PRIMARY KEY, value TEXT, expires REAL)")
                for i, (expiry, data) in enumerate([(now + 400, segments), (now + 980, segments),
                                                     (now - 60, segments), (now + 400, [])]):
                    db.execute("INSERT INTO transcripts VALUES (?, ?, ?)",
                               (str(i), json.dumps(dict(segments=data)), expiry))
                db.commit()
            before = (path.stat().st_mtime_ns, path.read_bytes())
            result = retention_probe.inspect_cache(path, now - 100, 1000, segments)
            self.assertEqual(result, dict(unexpired_segment_sets=2, inferred_predeployment=1,
                                          exact_segments_present=True))
            self.assertNotIn("private-marker", str(result))
            unknown = retention_probe.inspect_cache(path, now - 100)
            self.assertIsNone(unknown["inferred_predeployment"])
            self.assertIsNone(unknown["exact_segments_present"])
            self.assertFalse(retention_probe.inspect_cache(
                path, now - 100, expected=[dict(segments[0], start=0.1)])["exact_segments_present"])
            self.assertEqual(before, (path.stat().st_mtime_ns, path.read_bytes()))
            self.assertEqual(list(Path(home).iterdir()), [path])


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("ffmpeg"), "Linux FFmpeg exercise")
class Workload(unittest.TestCase):
    def run_pair(self, failure=False):
        import release_workload as probe
        from concurrent.futures import ThreadPoolExecutor
        loop = asyncio.new_event_loop()
        try:
            with tempfile.TemporaryDirectory() as home, patch.object(probe.media, "TMP", home), \
                    ThreadPoolExecutor(2) as workers:
                loop.set_default_executor(workers)
                op = probe.exercise(Path(home), 2, 1, 0, failure)
                if failure:
                    with patch.object(probe.media, "_grab", side_effect=OSError(errno.ENOSPC, "full")):
                        return loop.run_until_complete(op)
                return loop.run_until_complete(op)
        finally:
            loop.close()

    def test_pair(self):
        result = self.run_pair()
        self.assertGreaterEqual(result["scratch_mib"], 2)
        self.assertTrue(result["slots_recovered"] and result["cleanup"])

    def test_injected_full(self):
        result = self.run_pair(True)
        self.assertTrue(result["enospc"] and result["slots_recovered"] and result["cleanup"])


class SectionPolicy(unittest.TestCase):
    def test_identical_range_and_chapter_bypass_reads_and_writes(self):
        import pipeline
        import telemetry

        meta = dict(duration=100, video_key="Youtube:fixture",
                    chapters=[dict(title="Demo", start=60, end=80)])

        def fresh(*args):
            return dict(segments=[dict(start=1, end=2, text="fixture")])

        with (patch.object(pipeline.access, "POLICY", "private"),
              patch.object(pipeline.media, "probe", side_effect=lambda *a, **kw: meta.copy()),
              patch.object(pipeline.media, "download_audio", return_value=__file__) as download,
              patch.object(pipeline.deepgram, "transcribe", side_effect=fresh) as provider,
              patch.object(pipeline.transcript_cache, "get") as read,
              patch.object(pipeline.transcript_cache, "put") as write):
            for request in [dict(start=60, end=80), dict(chapter="Demo")]:
                for i in range(2):
                    with telemetry.capture() as obs:
                        result = pipeline.transcribe_cached("fixture", str(i), **request)
                    self.assertIs(obs["cache_hit"], False)
                    self.assertEqual(result["segments"][0]["start"], 61)
            self.assertEqual(download.call_count, 4)
            self.assertEqual(provider.call_count, 4)
            read.assert_not_called()
            write.assert_not_called()


class WorkerDisconnect(unittest.TestCase):
    def test_cancelled_client_holds_capacity_until_real_worker_cleanup(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading
        import admission
        import media

        async def scenario(root):
            gate = admission.Admission(2, 10, 4)
            release = threading.Event()
            ready = [threading.Event(), threading.Event()]

            def work(i):
                tag = f"disconnect-{i}"
                try:
                    (root / (tag + ".part")).write_bytes(bytes(1024**2))
                    ready[i].set()
                    if not release.wait(10):
                        raise TimeoutError
                finally:
                    media.cleanup(tag)

            async def request(i):
                async with gate.slot(str(i)):
                    await admission.offload(work, i)

            async def next_request():
                async with gate.slot("next"):
                    self.assertLessEqual(len(list(root.iterdir())), 1)

            pair = [asyncio.create_task(request(i)) for i in range(2)]
            try:
                for _ in range(200):
                    if all(e.is_set() for e in ready):
                        break
                    await asyncio.sleep(.01)
                self.assertTrue(all(e.is_set() for e in ready))
                queued = asyncio.create_task(next_request())
                await asyncio.sleep(0)
                for task in pair:
                    task.cancel()
                for task in pair:
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                self.assertEqual((gate.running, gate.waiting), (2, 1))
            finally:
                release.set()
            for _ in range(200):
                if queued.done() and gate.running == 0:
                    break
                await asyncio.sleep(.01)
            self.assertTrue(queued.done())
            await queued
            self.assertEqual((gate.running, gate.waiting), (0, 0))
            self.assertFalse(any(root.iterdir()))

        loop = asyncio.new_event_loop()
        try:
            with tempfile.TemporaryDirectory() as tmp, patch.object(media, "TMP", tmp), ThreadPoolExecutor(2) as pool:
                loop.set_default_executor(pool)
                loop.run_until_complete(scenario(Path(tmp)))
        finally:
            loop.close()
