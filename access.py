"""Per-call identity propagated to media workers, including nested pools."""
import hashlib
import json
import os
import re

from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from pathlib import Path

import signin

POLICY = os.environ.get("CACHE_POLICY", "private").strip().lower()
if POLICY not in ("public", "private", "disabled"):
    raise ValueError("CACHE_POLICY must be public, private or disabled")

_GUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")


def _guid(value):
    return (isinstance(value, str) and _GUID.fullmatch(value) is not None
            and value != "00000000-0000-0000-0000-000000000000")


def cookie_policy(owner, shared, provider, tenant, policy):
    """Validate in the disposable preflight and at startup. Never imply sharing."""
    owner = owner.strip()
    if shared not in ("0", "1"):
        raise ValueError("COOKIE_SHARED must be 0 or 1")
    if shared == "1":
        if owner:
            raise ValueError("COOKIE_SHARED conflicts with COOKIE_OWNER_ID")
        if provider != "entra" or not _guid(tenant) or policy != "private":
            raise ValueError("COOKIE_SHARED requires Entra tenant GUID and private caching")
    if owner:
        prefix, _, subject = owner.partition(":")
        if (prefix != provider or prefix not in signin.LABELS or not subject
                or re.search(r"[\s,*?]", subject)):
            raise ValueError("Invalid COOKIE_OWNER_ID")
    return owner, shared == "1"


OWNER, SHARED = cookie_policy(os.getenv("COOKIE_OWNER_ID", ""), os.getenv("COOKIE_SHARED", "0"),
                              signin.PROVIDER, signin.ENTRA_TENANT_ID, POLICY)


def merged_claims(claims):
    """Preserve the existing sign-in checks and display name, never join ID evidence."""
    upstream = claims.get("upstream_claims")
    return {**claims, **upstream} if isinstance(upstream, dict) else claims


def _identity_parts(source):
    if not isinstance(source, dict):
        return None, None, None
    tid, oid, sub = (source.get(k) for k in ("tid", "oid", "sub"))
    return (tid.lower() if _guid(tid) else None,
            oid.lower() if _guid(oid) else None,
            sub if isinstance(sub, str) and sub.strip() and sub != "?" else None)


def _resource_identity(claims):
    # FastMCP returns the verified provider claims and optionally a nested
    # snapshot. Never complete a partial pair using the other source.
    if signin.PROVIDER != "entra" or not _guid(signin.ENTRA_TENANT_ID):
        return None
    verified = claims.get("upstream_claims", claims)
    tid, oid, sub = _identity_parts(verified)
    if not oid or tid != signin.ENTRA_TENANT_ID.lower():
        return None
    if "sub" in verified and not sub:
        return None
    if verified is not claims:
        # A wrapper without identity fields is fine. A second identity must
        # independently identify the same user in the same resource tenant.
        outer_tid, outer_oid, outer_sub = _identity_parts(claims)
        if ("tid" in claims or "oid" in claims) and (outer_tid, outer_oid) != (tid, oid):
            return None
        if "sub" in claims and (not outer_sub or outer_sub != sub):
            return None
    return "entra:" + oid


def principal(claims):
    uid, display = signin.identity(merged_claims(claims))
    if not SHARED:
        return uid, display
    resource = _resource_identity(claims)
    if resource:
        return resource, display
    # Keep both sources in distinct positions. In particular, different guest
    # objects must not collapse onto one outer subject or an authorised oid.
    outer = _identity_parts(claims)
    nested = _identity_parts(claims.get("upstream_claims"))
    if not any(outer[1:] + nested[1:]):
        return "entra:?", display
    scope = json.dumps([signin.ENTRA_TENANT_ID.lower(), signin.CLIENT_ID, outer, nested]).encode()
    return "entra-sub:" + hashlib.sha256(scope).hexdigest(), display


def _permitted(uid, claims):
    if not SHARED:
        return OWNER and uid == OWNER and not uid.endswith(":?")
    # The MCP gate supplies authenticated claims. A fallback principal is
    # usable for private jobs, never as evidence of credential entitlement.
    resource = _resource_identity(claims)
    return resource is not None and uid == resource


_user = ContextVar("media_user", default="local")
_jar = ContextVar("media_session", default=None)


@contextmanager
def caller(uid, path, *, claims=None):
    session = None
    if _permitted(uid, claims or {}) and path and Path(path).is_file():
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
    if SHARED and authenticated():
        scope.extend(["shared-platforms-v1", signin.ENTRA_TENANT_ID.lower()])
    raw = json.dumps([scope, *parts], ensure_ascii=False)
    return "v2:" + hashlib.sha256(raw.encode()).hexdigest()


def submit(pool, fn, *args):
    return pool.submit(copy_context().run, fn, *args)


def pseudonym():
    import hmac
    secret = os.environ["MCP_JWT_SIGNING_KEY"].encode()
    return hmac.digest(secret, b"log:" + _user.get().encode(), "sha256").hex()[:16]
