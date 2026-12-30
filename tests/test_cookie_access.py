"""SEC-02A. Synthetic identities, jars, transports, caches and shell commands only."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import MagicMock, patch

import access
import cookie_store
import media
import signin
import transcript_cache


def guid(n):
    return f"aaaaaaa{n}-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


TENANT = guid(0)
IDS = ["entra:" + guid(i) for i in range(1, 5)]
VIDEO = "abcdefghijk"
URL = "https://youtu.be/" + VIDEO
SECRET = "synthetic-session-marker"
ROW = f".youtube.com\tTRUE\t/\tTRUE\t0\tSID\t{SECRET}\n"


def metadata(**changes):
    result = dict(id=VIDEO, extractor_key="Youtube", age_limit=0, availability="public",
                  title="anonymous", live_status="not_live", formats=[dict(
                      url="https://example.googlevideo.com/videoplayback", format_id="18")])
    result.update(changes)
    return result


class Policy(unittest.TestCase):
    def test_configuration(self):
        policy = access.cookie_policy
        self.assertEqual(policy("", "0", "google", "", "private"), ("", False))
        self.assertEqual(policy("google:123", "0", "google", "", "private"), ("google:123", False))
        self.assertEqual(policy("", "1", "entra", TENANT, "private"), ("", True))
        for value in ("", "true", "yes", "2", "*", " 1", IDS[0]):
            with self.assertRaises(ValueError):
                policy("", value, "entra", TENANT, "private")
        for args in [(IDS[1], "1", "entra", TENANT, "private"),
                     ("", "1", "google", TENANT, "private"),
                     ("", "1", "entra", "common", "private"),
                     ("", "1", "entra", TENANT, "public"),
                     ("entra:?", "0", "entra", TENANT, "private"),
                     ("*", "0", "entra", TENANT, "private")]:
            with self.assertRaises(ValueError):
                policy(*args)

    def test_invalid_application_preflight_is_redacted(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(PATH=os.environ["PATH"], HOME=home, AUTH_PROVIDER="entra", ENTRA_TENANT_ID=TENANT,
                       AUTH_CLIENT_ID="fixture", AUTH_CLIENT_SECRET="fixture", PUBLIC_URL="https://example.org",
                       DEEPGRAM_API_KEY="fixture", MCP_JWT_SIGNING_KEY="x"*40, COOKIE_SHARED=SECRET)
            code = """import preflight, tempfile
from unittest.mock import patch
with tempfile.TemporaryFile() as f, patch.object(tempfile,'TemporaryFile',return_value=f):
    preflight.validate()
"""
            result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=25)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("COOKIE_SHARED", result.stderr)
            self.assertNotIn(SECRET, result.stdout + result.stderr)

    def test_smoke_is_anonymous_even_with_both_variables(self):
        with tempfile.TemporaryDirectory() as tmp:
            for tool, command in (("python", "exit 0"), ("yt-dlp", 'echo "$@" >> "$RECORD"; exit 1')):
                path = Path(tmp, tool)
                path.write_text("#!/bin/sh\n" + command + "\n")
                path.chmod(0o700)
            record = Path(tmp, "calls")
            env = dict(PATH=tmp, COOKIE_OWNER_ID=IDS[0], COOKIE_SHARED="1", RECORD=str(record))
            result = subprocess.run(["/bin/sh", "smoke.sh"], env=env, capture_output=True)
            self.assertEqual(result.returncode, 1)
            calls = record.read_text().splitlines()
            self.assertEqual(len(calls), 1)
            self.assertIn("--no-cookies", calls[0])
            self.assertIn("--ignore-config", calls[0])
            self.assertNotIn("--cookies ", calls[0])


class Shared(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.tmp / "fixture"
        self.path.write_text(ROW + ROW.replace(".youtube.com", ".example.org").replace(SECRET, "unrelated"))
        self.enterContext(patch.multiple(access, SHARED=True, OWNER="", POLICY="private"))
        self.enterContext(patch.multiple(signin, PROVIDER="entra", ENTRA_TENANT_ID=TENANT))
        self.enterContext(patch.multiple(media, TMP=str(self.tmp), COOKIES_FILE=str(self.path)))

    def caller(self, n):
        return access.caller(IDS[n-1], self.path, claims=dict(oid=guid(n), tid=TENANT))

    def test_verified_subject_only(self):
        for claims in ({}, {"sub": guid(1), "tid": TENANT}, {"oid": guid(1)},
                       {"oid": guid(1), "tid": guid(9)}, {"oid": guid(2), "tid": TENANT},
                       {"oid": [guid(1)], "tid": TENANT}, {"preferred_username": IDS[0]},
                       {"oid": guid(3), "tid": TENANT, "groups": IDS}):
            with patch.object(Path, "read_bytes") as read, access.caller(IDS[0], self.path, claims=claims):
                self.assertFalse(access.authenticated())
                read.assert_not_called()
        with self.caller(1):
            self.assertTrue(access.authenticated())
            with access.caller("local", self.path):
                self.assertFalse(access.authenticated())
            self.assertTrue(access.authenticated())
        self.assertFalse(access.authenticated())
        self.path.unlink()
        with self.caller(1):
            self.assertFalse(access.authenticated())

    def test_fallback_principal_cannot_read_export(self):
        for claims in ({"sub": guid(1)}, {"oid": guid(1)}, {"tid": TENANT, "sub": guid(1)},
                       {"oid": guid(1), "upstream_claims": {"oid": guid(1), "tid": TENANT}},
                       {"oid": guid(1), "tid": TENANT, "upstream_claims": {"oid": guid(2), "tid": TENANT}}):
            uid = access.principal(claims)[0]
            self.assertTrue(uid.startswith("entra-sub:"))
            with patch.object(Path, "read_bytes") as read, access.caller(uid, self.path, claims=claims):
                self.assertFalse(access.authenticated())
                read.assert_not_called()
        good = {"tid": TENANT, "oid": guid(1)}
        with access.caller(IDS[1], self.path, claims=good):
            self.assertFalse(access.authenticated())

    def test_parallel_nested_worker_reset_and_private_cache(self):
        barrier = threading.Barrier(2)

        def inner():
            barrier.wait(timeout=5)
            return access.authenticated(), transcript_cache.key("Youtube:x", None, public=True)

        def outer(n):
            with self.caller(n):
                return access.submit(second, inner).result(timeout=10)

        with ThreadPoolExecutor(2) as first, ThreadPoolExecutor(2) as second:
            a, b, c, d = first.map(outer, [1, 3, 2, 4])
            self.assertEqual([v[0] for v in (a, b, c, d)], [True, True, True, True])
            self.assertEqual(len({v[1] for v in (a, b, c, d)}), 4)
            self.assertFalse(first.submit(access.authenticated).result())
            self.assertFalse(second.submit(access.authenticated).result())
        with patch.object(transcript_cache, "PATH", str(self.tmp / "db")):
            transcript_cache.put(a[1], {"transcript": "one"})
            with self.caller(1):
                self.assertEqual(transcript_cache.get(transcript_cache.key("Youtube:x", None, public=True)), {"transcript": "one"})
            for other in (b, c, d):
                self.assertIsNone(transcript_cache.get(other[1]))
            with patch.object(access, "SHARED", False), patch.object(access, "OWNER", IDS[0]), self.caller(1):
                self.assertNotEqual(a[1], transcript_cache.key("Youtube:x", None, public=True))

    def run_retry(self, anonymous, signed, *, user=1, target=URL, opts=None):
        self.calls, self.processed, streams = [], [], []

        def factory(options):
            index = len(self.calls)
            jar = options.get("cookiefile")
            self.calls.append(bool(jar))
            if jar:
                streams.append(jar)
                self.assertIn(SECRET, jar.getvalue())
                self.assertNotIn("unrelated", jar.getvalue())
            ydl = MagicMock()
            ydl.__enter__.return_value = ydl

            def extract(url, **kw):
                if not index:
                    raise Exception(SECRET)
                self.assertEqual(url, "https://www.youtube.com/watch?v=" + VIDEO)
                self.assertEqual(kw, dict(ie_key="Youtube", process=False, download=False))
                answer = signed if jar else anonymous
                if isinstance(answer, BaseException):
                    raise answer
                return answer

            def process(info, download):
                self.assertFalse(jar)
                self.assertFalse(list(self.tmp.glob("*.cookies.txt")))
                self.assertTrue(download)
                self.processed.append(info)
                return info

            ydl.extract_info.side_effect = extract
            ydl.process_ie_result.side_effect = process
            return ydl

        try:
            with self.caller(user), patch.object(media.yt_dlp, "YoutubeDL", factory):
                return media._ytdl(target, opts or {}, "synthetic", download=True)
        finally:
            self.assertFalse(access.authenticated())
            self.assertTrue(all(stream.closed for stream in streams))
            self.assertEqual(list(self.tmp.glob("*.cookies.txt")), [])

    def test_authorised_anonymous_first_and_clean_download(self):
        for user in (1, 2, 3):
            signed = metadata(title=SECRET, cookies=SECRET, webpage_url=SECRET)
            signed["formats"][0]["url"] += "?account=" + SECRET
            signed["formats"][0]["http_headers"] = {"Cookie": SECRET}
            signed["formats"].append(dict(signed["formats"][0], format_id="premium"))
            result = self.run_retry(metadata(), signed, user=user)
            self.assertEqual(self.calls, [False, False, True, False])
            self.assertEqual(result, metadata())
            self.assertNotIn(SECRET, repr(result))

    def test_no_fallback(self):
        for user, target, opts in [(1, URL, {"getcomments": True}),
                                    (1, URL, {"extract_flat": True}), (1, "ytsearch1:cats", {}),
                                    (1, URL.replace("youtu.be", "evil.youtube.com"), {}),
                                    (1, URL.replace("youtu.be", "youtu.be@example.org"), {}),
                                    (1, "https://www.youtube.com/redirect?q=" + URL, {}),
                                    (1, "https://www.youtube.com/watch?v=" + VIDEO + "&v=" + VIDEO, {})]:
            with self.assertRaises(media.UserError):
                self.run_retry(metadata(), metadata(), user=user, target=target, opts=opts)
            self.assertEqual(self.calls, [False])

    def test_unknown_or_restricted_before_and_after_cookie(self):
        cases = [metadata(availability=value) for value in
                 (None, "private", "unlisted", "premium_only", "subscriber_only", "needs_auth")]
        cases += [None, {}, metadata(age_limit=None), metadata(age_limit=18), metadata(id="different"),
                  metadata(extractor_key="Generic"), metadata(_type="playlist"), metadata(_type="url"),
                  metadata(live_status="is_live"), metadata(is_private=True), metadata(formats=[]),
                  metadata(has_drm=True), metadata(needs_subscription=True), metadata(needs_premium=True),
                  metadata(formats=[dict(url="https://example.org/", format_id="18")])]
        for bad in cases:
            for before in (True, False):
                with self.subTest(bad=bad, before=before), self.assertRaises(media.UserError):
                    self.run_retry(bad if before else metadata(), metadata() if before else bad)
                self.assertEqual(self.calls, [False, False] if before else [False, False, True])
                self.assertFalse(self.processed)
        signed = metadata()
        signed["formats"][0]["format_id"] = "premium"
        with self.assertRaises(media.UserError):
            self.run_retry(metadata(), signed)
        self.assertFalse(self.processed)

    def test_errors_and_worker_interruption_leave_no_secrets(self):
        for error in (Exception(SECRET), KeyboardInterrupt()):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr), self.assertLogs("transcribe-mcp", "INFO") as logs:
                with self.assertRaises(KeyboardInterrupt if isinstance(error, KeyboardInterrupt) else media.UserError) as caught:
                    self.run_retry(metadata(), error)
            self.assertNotIn(SECRET, str(caught.exception) + str(logs.output) + stderr.getvalue())
        self.path.write_text(ROW.replace("\t0\t", "\tbad\t"))
        with self.assertRaisesRegex(media.UserError, "Invalid platform session"):
            self.run_retry(metadata(), metadata())
        self.assertEqual(self.calls, [])

    def test_real_ydl_processes_only_anonymous_metadata(self):
        # Exercise the real YoutubeDL result processor and jar loader, replacing
        # only network extraction. Do not let any code open a URL.
        from yt_dlp import YoutubeDL

        seen = []

        def extract(ydl, url, **kw):
            seen.append(bool(ydl.params.get("cookiefile")))
            if len(seen) == 1:
                raise RuntimeError("synthetic first failure")
            data = metadata()
            if seen[-1]:
                self.assertEqual([c.value for c in ydl.cookiejar], [SECRET])
                data["title"] = SECRET
                data["formats"][0]["url"] += "?renewed=1"
            return data

        with self.caller(2), patch.object(YoutubeDL, "extract_info", extract), \
                patch.object(YoutubeDL, "urlopen", side_effect=AssertionError) as network:
            info = media._ytdl(URL, {"quiet": True, "format": "best"}, "offline")
            network.assert_not_called()
            self.assertEqual(seen, [False, False, True])
            self.assertEqual(info["title"], "anonymous")
            self.assertNotIn(SECRET, repr(info))
            self.assertNotIn("renewed=1", repr(info))
        self.assertFalse(list(self.tmp.glob("*.cookies.txt")))

    def test_anonymous_success_never_copies_session(self):
        with self.caller(1), patch.object(media.io, "StringIO") as copy, \
                patch.object(media.yt_dlp, "YoutubeDL") as ydl:
            ydl.return_value.__enter__.return_value.extract_info.return_value = metadata()
            self.assertEqual(media._ytdl(URL, {}, "fixture"), metadata())
            copy.assert_not_called()

    def test_frame_subprocess_does_not_receive_session_headers(self):
        fmt = dict(url="https://cdn.example/video", cookies=SECRET,
                   http_headers={"cookie": SECRET, "Authorization": SECRET, "X-CSRFToken": SECRET, "User-Agent": "ok"})
        with self.caller(2), patch.object(media, "is_public_host", return_value=True), \
                patch.object(media, "_video_stream", return_value=({}, fmt)), \
                patch.object(media, "_summary", return_value={}), \
                patch.object(media, "_grab", return_value=b"jpeg") as grab:
            media.frames(URL, [1], "fixture")
            self.assertNotIn(SECRET, repr(grab.call_args))
            self.assertIn("User-Agent: ok", repr(grab.call_args))

    def test_no_cross_session_after_revocation_or_rotation(self):
        with self.caller(1):
            original = access.scoped("key")
        with patch.object(access, "SHARED", False), self.caller(1):
            self.assertFalse(access.authenticated())
            self.assertNotEqual(original, access.scoped("key"))
        self.path.write_text(ROW.replace(SECRET, "second"))
        with self.caller(1):
            self.assertNotEqual(original, access.scoped("key"))

    def test_missing_or_incomplete_subject_never_becomes_a_common_identity(self):
        for claims in ({}, {"sub": "?"}, {"sub": " "}, {"tid": TENANT},
                       {"upstream_claims": {"oid": "invalid", "sub": []}}):
            self.assertEqual(access.principal(claims)[0], "entra:?")
        full = dict(oid=guid(1), tid=TENANT, sub="one")
        for claims in (full, dict(upstream_claims=full), dict(full, upstream_claims=full)):
            self.assertEqual(access.principal(claims)[0], IDS[0])
            with access.caller(IDS[0], self.path, claims=claims):
                self.assertTrue(access.authenticated())
        for claims in (dict(full, upstream_claims={"tid": TENANT}),
                       dict(full, upstream_claims=dict(full, sub="two")),
                       dict(full, upstream_claims=dict(full, tid=guid(9)))):
            self.assertNotEqual(access.principal(claims)[0], IDS[0])
            with access.caller(IDS[0], self.path, claims=claims):
                self.assertFalse(access.authenticated())

    def test_real_native_download_keeps_signed_link_out_of_results_and_logs(self):
        self.native_download(False)

    def test_native_failure_redacts_transport_exception(self):
        self.native_download(True)

    def native_download(self, failure):
        from yt_dlp import YoutubeDL
        from yt_dlp.networking import Response

        opened = []
        signed_url = metadata()["formats"][0]["url"] + "?signature=" + SECRET
        destination = self.tmp / "download.mp4"

        def extract(ydl, url, **kw):
            if kw.get("process") is not False:
                raise RuntimeError("first anonymous attempt failed")
            data = metadata()
            data["formats"][0]["ext"] = "mp4"
            if ydl.params.get("cookiefile"):
                data.update(title=SECRET, description=SECRET, webpage_url=signed_url)
                data["formats"][0].update(url=signed_url, cookies=SECRET,
                                          http_headers={"Authorization": SECRET})
            return data

        def transport(ydl, request):
            opened.append((request.url, repr(request.headers), ydl.params.get("cookiefile")))
            if failure:
                raise RuntimeError(request.url)
            return Response(io.BytesIO(b"fixture"), request.url, {"Content-Length": "7"})

        stderr = io.StringIO()
        with self.caller(1), patch.object(YoutubeDL, "extract_info", extract), \
                patch.object(YoutubeDL, "urlopen", transport), contextlib.redirect_stderr(stderr), \
                self.assertLogs("transcribe-mcp", "INFO") as logs, \
                patch.object(transcript_cache, "PATH", str(self.tmp / "cache")):
            opts = dict(quiet=True, format="best", outtmpl=str(destination))
            if failure:
                with self.assertRaises(media.UserError) as caught:
                    media._ytdl(URL, opts, "native", download=True)
                self.assertEqual(opened[0][0], signed_url)
                self.assertNotIn(SECRET, str(caught.exception) + stderr.getvalue() + repr(logs.output))
                self.assertFalse(list(self.tmp.glob("*.cookies.txt")))
                return
            result = media._ytdl(URL, opts, "native", download=True)
            self.assertEqual(destination.read_bytes(), b"fixture")
            self.assertEqual(len(opened), 1)
            self.assertEqual(opened[0][0], signed_url)
            self.assertNotIn(SECRET, opened[0][1])
            self.assertIsNone(opened[0][2])
            summary = media._summary(result, URL)
            transcript_cache.put("sample", {"transcript": "sample", "segments": [], **summary})
            self.assertNotIn(SECRET.encode(), (self.tmp / "cache").read_bytes())
            self.assertNotIn(SECRET, repr(result) + repr(summary) + stderr.getvalue() + repr(logs.output))

    def test_transport_is_per_instance_and_restored_on_failure(self):
        url = metadata()["formats"][0]["url"]
        mapping = {url: url + "?signed=" + SECRET}
        clean = MagicMock()
        original = clean.urlopen
        request = media.MediaRequest(url)

        def fail(info, download):
            clean.urlopen(request)
            clean.urlopen(media.MediaRequest(url + "?other"))
            self.assertEqual(request.url, url)
            self.assertNotIn(SECRET, repr(info))
            raise RuntimeError("fixture failure")

        clean.process_ie_result.side_effect = fail
        with self.assertRaises(RuntimeError):
            media._process_public(clean, metadata(), mapping, True)
        self.assertIs(clean.urlopen, original)
        self.assertEqual(mapping, {})
        self.assertIn(SECRET, original.call_args_list[0].args[0].url)
        self.assertNotIn(SECRET, original.call_args_list[1].args[0].url)

    def test_shared_frame_command_never_receives_authenticated_urls(self):
        public = metadata()
        signed = metadata(title=SECRET, webpage_url=SECRET)
        signed["formats"][0].update(url=signed["formats"][0]["url"] + "?account=" + SECRET,
                                    cookies=SECRET, http_headers={"X-Account": SECRET})
        with self.caller(2), patch.object(media, "is_public_host", return_value=True), \
                patch.object(media.yt_dlp, "YoutubeDL") as constructor, \
                patch.object(media.subprocess, "run", return_value=subprocess.CompletedProcess(
                    [], 0, stdout=b"jpeg", stderr=SECRET.encode())) as run:
            ydl = constructor.return_value.__enter__.return_value
            ydl.extract_info.side_effect = [RuntimeError("anonymous"), public, signed]
            ydl.process_ie_result.side_effect = lambda data, download: dict(data, **data["formats"][0])
            response = media.frames(URL, [1], "frames")
            self.assertNotIn(SECRET, repr(response) + repr(run.call_args))
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[0], "ffmpeg")
            self.assertEqual(cmd[cmd.index("-i") + 1], public["formats"][0]["url"])


class CookieStorage(unittest.TestCase):
    def test_startup_filters_before_writing_private_file(self):
        raw = (ROW + ROW.replace("SID", "PREF").replace(SECRET, "preferences")
               + ROW.replace(".youtube.com", ".google.com").replace(SECRET, "other")
               + "#HttpOnly_" + ROW.replace("SID", "__Secure-3PAPISID"))
        with tempfile.TemporaryDirectory() as directory, patch.object(cookie_store, "check_scratch", return_value=directory):
            path = Path(cookie_store.prepare(io.BytesIO(raw.encode())))
            self.assertEqual(path.parent, Path(directory))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.read_bytes().count(SECRET.encode()), 2)
            self.assertNotIn(b"preferences", path.read_bytes())
            self.assertNotIn(b"other", path.read_bytes())
            self.assertEqual(cookie_store.filtered_jar(path.read_bytes().splitlines()), path.read_bytes())
            self.assertEqual(cookie_store.prepare(io.BytesIO(b"invalid")), "")
            with patch.object(os, "fchmod", side_effect=OSError("filesystem")), self.assertRaises(OSError):
                cookie_store.prepare(io.BytesIO(raw.encode()))
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_scratch_requires_real_private_mount(self):
        from types import SimpleNamespace
        for fs, mode, uid, valid in (("tmpfs", 0o700, 10001, True), ("overlay", 0o700, 10001, False),
                                      ("tmpfs", 0o755, 10001, False), ("tmpfs", 0o700, 0, False)):
            mount = f"1 2 0:3 / /scratch rw - {fs} tmpfs rw"
            with patch.object(Path, "read_text", return_value=mount), patch.object(os, "geteuid", return_value=10001), \
                    patch.object(Path, "lstat", return_value=SimpleNamespace(st_mode=0o040000 | mode, st_uid=uid)):
                if valid:
                    self.assertEqual(cookie_store.check_scratch(), Path("/scratch"))
                else:
                    with self.assertRaises(ValueError):
                        cookie_store.check_scratch()
        script = Path("storage-init.sh").read_text()
        self.assertNotIn("/tmp/cookies", script)
        self.assertIn("--bounding-set=-all", script.split("cookie_store.py")[0])
        self.assertIn("cookie_store.py", Path("Dockerfile").read_text())


class MultiPlatform(unittest.TestCase):
    domains = ("youtube.com", "instagram.com", "bbc.co.uk", "bbc.com", "itv.com", "tiktok.com")

    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory, "fixture")
        self.path.write_text("".join(
            f".{host}\tTRUE\t/\tFALSE\t0\tSID\tsynthetic-{host}\n"
            for host in (*self.domains, "co.uk", "google.com", "evilinstagram.com", "itv.com.example.org")))
        self.enterContext(patch.multiple(access, SHARED=True, OWNER="", POLICY="private"))
        self.enterContext(patch.multiple(signin, PROVIDER="entra", ENTRA_TENANT_ID=TENANT))
        self.enterContext(patch.object(media, "COOKIES_FILE", str(self.path)))

    def caller(self, n):
        return access.caller(IDS[n-1], self.path, claims=dict(oid=guid(n), tid=TENANT))

    def test_one_export_domain_and_protocol_boundaries(self):
        from yt_dlp.cookies import YoutubeDLCookieJar
        filtered = cookie_store.filtered_jar(self.path.read_bytes().splitlines())
        self.assertNotIn(b"google.com", filtered)
        self.assertNotIn(b"evilinstagram", filtered)
        self.assertNotIn(b"example.org", filtered)
        with self.caller(1):
            for host in self.domains:
                with self.subTest(host=host):
                    url = "https://www." + host + "/watch"
                    site, text = media._session_for(url)
                    self.assertEqual(site, cookie_store.SITES[host])
                    jar = YoutubeDLCookieJar(io.StringIO(text))
                    jar.load()
                    self.assertEqual(jar.get_cookie_header(url), "SID=synthetic-" + host)
                    self.assertFalse(jar.get_cookie_header(url.replace("https:", "http:")))
                    self.assertFalse(jar.get_cookie_header("https://" + host + ".example.org"))
                    self.assertFalse(jar.get_cookie_header("https://not" + host))
                    for other in self.domains:
                        if cookie_store.SITES[other] != site:
                            self.assertFalse(jar.get_cookie_header("https://" + other))
            for url in ("https://evilinstagram.com", "https://itv.com.evil.org", "http://bbc.com",
                        "https://user@www.youtube.com", "https://www.itv.com:8443", "https://co.uk",
                        "https://www.bbc.co.uk@evil.org/", "https://example.org/?url=tiktok.com"):
                self.assertEqual(media._session_for(url), (None, None))
            self.assertEqual(media._session_for(URL)[0], "youtube")

    def test_shared_and_single_owner_use_real_yt_dlp_cookie_loader(self):
        from yt_dlp import YoutubeDL
        for shared in (False, True):
            owner = "" if shared else IDS[0]
            with patch.multiple(access, SHARED=shared, OWNER=owner):
                for host in self.domains[1:]:
                    url = "https://www." + host + "/video"
                    calls = []

                    def extract(ydl, target, **kwargs):
                        stream = ydl.params.get("cookiefile")
                        calls.append(stream)
                        if not stream:
                            raise RuntimeError("session required")
                        self.assertEqual(ydl.cookiejar.get_cookie_header(target), "SID=synthetic-" + host)
                        self.assertFalse(ydl.cookiejar.get_cookie_header("https://youtube.com"))
                        # No cookie serialisation into yt-dlp results or FFmpeg arguments.
                        self.assertEqual(ydl.cookiejar.get_cookies_for_url(target), [])
                        result = {"url": target}
                        self.assertNotIn("Cookie", ydl._calc_headers(result))
                        self.assertNotIn("cookies", result)
                        return result

                    with self.subTest(host=host, shared=shared), self.caller(1), \
                            patch.object(YoutubeDL, "extract_info", extract), \
                            patch.object(YoutubeDL, "urlopen", side_effect=AssertionError) as network:
                        self.assertEqual(media._ytdl(url, {}, "fixture"), {"url": url})
                        network.assert_not_called()
                        self.assertEqual(len(calls), 2 if shared and host != "tiktok.com" else 1)
                        self.assertTrue(calls[-1].closed)

    def test_no_session_no_retry_and_owner_denial(self):
        with patch.multiple(access, SHARED=False, OWNER=IDS[0]), self.caller(2):
            self.assertEqual(media._session_for(URL), (None, None))
        self.path.write_text(ROW)
        with self.caller(1), patch.object(media.yt_dlp, "YoutubeDL") as ydl:
            ydl.return_value.__enter__.return_value.extract_info.side_effect = RuntimeError("no login")
            with self.assertRaises(media.UserError):
                media._ytdl("https://www.instagram.com/p/x/", {}, "test")
            ydl.assert_called_once()
            self.assertNotIn("cookiefile", ydl.call_args.args[0])

    def test_concurrent_platform_sessions_are_independent(self):
        barrier = threading.Barrier(2)

        def extract(ydl, target, **kwargs):
            stream = ydl.params.get("cookiefile")
            if not stream:
                raise RuntimeError("session required")
            barrier.wait(timeout=5)
            return stream, stream.getvalue()

        with ThreadPoolExecutor(2) as pool, patch.object(media.yt_dlp.YoutubeDL, "extract_info", extract):
            with self.caller(1):
                first = access.submit(pool, media._ytdl, "https://www.itv.com/hub/x", {}, "a")
            with self.caller(2):
                second = access.submit(pool, media._ytdl, "https://www.tiktok.com/@b/video/1", {}, "b")
            a, b = first.result(), second.result()
            self.assertTrue(a[0].closed and b[0].closed)
            self.assertIn("synthetic-itv.com", a[1])
            self.assertNotIn("synthetic-tiktok.com", a[1])
            self.assertIn("synthetic-tiktok.com", b[1])
            self.assertNotIn("synthetic-itv.com", b[1])
            self.assertFalse(pool.submit(access.authenticated).result())
