"""Periodic expiry for existing SQLite caches. Never open the OAuth store."""
import logging
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

import transcript_cache
from music_id import cache as music_cache

INTERVAL_S = 3600
BATCH = 500
log = logging.getLogger("transcribe-mcp")


def sweep() -> None:
    cutoff = time.time()
    for path, tables in ((transcript_cache.PATH, ("transcripts", "embeddings")),
                         (music_cache.PATH, ("music",))):
        try:
            file = Path(path)
            if not file.is_file():
                continue
            with closing(sqlite3.connect(file.resolve().as_uri() + "?mode=rw",
                                         uri=True, timeout=1)) as con:
                existing = {row[0] for row in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'")}
                for table in tables:
                    if table in existing:
                        # Table names come only from the fixed tuples above.
                        with con:
                            con.execute(f"DELETE FROM {table} WHERE rowid IN "
                                        f"(SELECT rowid FROM {table} WHERE expires <= ? LIMIT ?)",
                                        (cutoff, BATCH))
        except (sqlite3.Error, OSError):
            log.warning("Cache maintenance skipped an unavailable database")


def run(stop: threading.Event) -> None:
    while not stop.is_set():
        sweep()
        if stop.wait(INTERVAL_S):
            return
