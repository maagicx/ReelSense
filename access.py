"""Per-call identity propagated to media workers, including nested pools."""
import hashlib
import json
import os
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from pathlib import Path

POLICY = os.environ.get("CACHE_POLICY", "private").strip().lower()
if POLICY not in ("public", "private", "disabled"):
    raise ValueError("CACHE_POLICY must be public, private or disabled")

OWNER = os.environ.get("COOKIE_OWNER_ID", "").strip()
_user = ContextVar("media_user", default="local")
_jar = ContextVar("media_session", default=None)


@contextmanager
def caller(uid, path):
    session = None
    if OWNER and uid == OWNER and not uid.endswith(":?") and path and Path(path).is_file():
        session = Path(path).read_bytes()
    user = _user.set(uid)
    jar = _jar.set(session)
    try:
        yield
    finally:
        _jar.reset(jar)
        _user.reset(user)


def cookie_bytes():
    return _jar.get()


def authenticated():
    return _jar.get() is not None


def scoped(*parts, public=False):
    share = POLICY == "public" and public and not authenticated()
    fingerprint = hashlib.sha256(cookie_bytes()).hexdigest() if authenticated() else None
    scope = ["public"] if share else ["private", _user.get(), fingerprint]
    raw = json.dumps([scope, *parts], ensure_ascii=False)
    return "v2:" + hashlib.sha256(raw.encode()).hexdigest()


def submit(pool, fn, *args):
    return pool.submit(copy_context().run, fn, *args)


def pseudonym():
    import hmac
    secret = os.environ["MCP_JWT_SIGNING_KEY"].encode()
    return hmac.digest(secret, b"log:" + _user.get().encode(), "sha256").hex()[:16]
