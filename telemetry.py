"""Request-local observations. Attempting an HTTP request does not establish billing."""
import time
from contextlib import contextmanager
from contextvars import ContextVar

_current = ContextVar("observations", default=None)


@contextmanager
def capture():
    fields = {"transcription_provider_called": False, "embedding_provider_called": False,
              "matching_method": None, "cache_hit": None}
    token = _current.set(fields)
    try:
        yield fields
    finally:
        _current.reset(token)


def mark(**fields):
    active = _current.get()
    if active is not None:
        active.update(fields)


def duration(started):
    return int((time.monotonic() - started) * 1000)


def unknown():
    return dict.fromkeys(("cache_hit", "transcription_provider_called", "embedding_provider_called",
                          "matching_method", "processing_duration_ms", "speaker_count"))
