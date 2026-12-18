import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import cache_maintenance as maintenance
import embeddings
import transcript_cache
from music_id import cache as music


class Maintenance(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(transcript_cache, "PATH", str(root / "with #.sqlite")))
        self.enterContext(patch.object(music, "PATH", str(root / "music.sqlite")))

    def test_idle_expiry(self):
        with patch("time.time", return_value=100) as clock:
            music.add_requests(9)
            for key, ttl in (("old", 5), ("live", 50)):
                transcript_cache.put(key, {"transcript": key}, ttl)
                music.put(key, {"tracks": []}, ttl)
                with patch.object(embeddings, "TTL_S", ttl):
                    embeddings._store(key, [[1.0]])

            def wait(interval):
                self.assertEqual(interval, 3600)
                if clock.return_value == 100:
                    clock.return_value = 105
                    return False
                return True

            stop = Mock()
            stop.is_set.return_value = False
            stop.wait.side_effect = wait
            maintenance.run(stop)
            self.assertEqual(stop.wait.call_count, 2)
            for store, table in ((music, "music"), (transcript_cache, "transcripts"),
                                 (transcript_cache, "embeddings")):
                with closing(sqlite3.connect(store.PATH)) as db:
                    self.assertEqual(db.execute(f"SELECT key FROM {table}").fetchall(), [("live",)])
            self.assertEqual(music.requests_this_month(), 9)

    def test_missing_and_bounded(self):
        maintenance.sweep()
        self.assertFalse(Path(music.PATH).exists())
        with patch("time.time", return_value=100):
            for key in ("a", "b"):
                music.put(key, {}, 1)
        with patch.object(maintenance, "BATCH", 1):
            maintenance.sweep()
            with closing(sqlite3.connect(music.PATH)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM music").fetchone(), (1,))
        self.assertFalse(Path(transcript_cache.PATH).exists())

    def test_broken_cache_does_not_block_other_file(self):
        Path(transcript_cache.PATH).write_bytes(b"invalid sqlite file")
        with patch("time.time", return_value=100):
            music.put("a", {}, 1)
        with self.assertLogs("transcribe-mcp", "WARNING"):
            maintenance.sweep()
        with closing(sqlite3.connect(music.PATH)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM music").fetchone(), (0,))
