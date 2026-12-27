"""Offline read-only transcript retention evidence. Never import the application."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import time


def inspect_cache(path, cutoff, ttl=None, expected=None):
    if ttl is not None and ttl <= 0:
        raise ValueError("Expected a positive historical TTL")
    if cutoff >= time.time():
        raise ValueError("Creation time must precede the check")
    counts = {"unexpired_segment_sets": 0,
              "inferred_predeployment": 0 if ttl is not None else None,
              "exact_segments_present": False if expected is not None else None}
    if expected is not None and (not isinstance(expected, list) or not expected):
        raise ValueError("Expected nonempty segments")
    # Never use immutable=1 on a live database. Respect SQLite locking.
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro",
                                 uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        rows = db.execute("SELECT value, expires FROM transcripts WHERE expires > ?", (time.time(),))
        for raw, expiry in rows:
            record = json.loads(raw)
            segments = record.get("segments")
            if not isinstance(segments, list) or not segments:
                continue
            if not all(isinstance(s, dict) and {"text", "start", "end"} <= s.keys() for s in segments):
                continue
            counts["unexpired_segment_sets"] += 1
            if ttl is not None and expiry - ttl < cutoff:
                counts["inferred_predeployment"] += 1
            if expected is not None and segments == expected:
                counts["exact_segments_present"] = True
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("created")
    parser.add_argument("--ttl", type=int)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    try:
        created = datetime.fromisoformat(args.created.replace("Z", "+00:00"))
        if created.tzinfo is None:
            raise ValueError
        reference = json.loads(args.reference.read_bytes())["segments"] if args.reference else None
        if args.reference and not reference:
            raise ValueError
        print(json.dumps(inspect_cache(Path("/data/transcript_cache.sqlite"), created.timestamp(),
                                       args.ttl, reference)))
    except (OSError, sqlite3.Error, TypeError, KeyError, AttributeError, ValueError):
        raise SystemExit("Inconclusive. Check the read-only mount, cache schema, time and reference.") from None
