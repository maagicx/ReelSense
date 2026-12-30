import asyncio
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

import access
import admission
import deepgram
import embeddings
import media
import pipeline
import transcript_cache


class Limits(unittest.TestCase):
    def test_download_limits(self):
        with patch("media.time.monotonic", side_effect=[0, 1, 2, 99999]):
            guard = media._download_guard(4)
            guard({"downloaded_bytes": 4})
            with self.assertRaisesRegex(media.UserError, "size"):
                guard({"downloaded_bytes": 5})
            with self.assertRaisesRegex(media.UserError, "time"):
                guard({})

    def test_launchers(self):
        for script in ("run.bat", "update.bat"):
            self.assertIn("release.ps1", Path(script).read_text())
        for key in ("RS_CPUS", "RS_MEMORY", "RS_PIDS", "RS_SCRATCH"):
            for file in ("release.ps1", "docker-compose.yml", ".env.example"):
                self.assertIn(key, Path(file).read_text())


class Queue(unittest.IsolatedAsyncioTestCase):
    async def test_saturation_cancel_and_failure(self):
        gate = admission.Admission(1, 1, 1)

        async def run(user):
            async with gate.slot(user):
                raise ValueError

        async with gate.slot("a"):
            with self.assertRaises(admission.Busy):
                await run("a")
            task = asyncio.create_task(run("b"))
            await asyncio.sleep(0)
            with self.assertRaises(admission.Busy):
                await run("c")
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        with self.assertRaises(ValueError):
            await run("a")
        self.assertFalse(gate.counts)
        self.assertEqual(gate.running, 0)

    async def test_background_and_round_robin(self):
        gate = admission.Admission(1, 4, 4)
        order = []

        async def run(user):
            async with gate.slot(user):
                order.append(user)

        async with gate.slot("a"):
            future = admission.track(asyncio.get_running_loop().create_future())
        tasks = [asyncio.create_task(run(u)) for u in "bbc"]
        await asyncio.sleep(0)
        self.assertFalse(order)
        future.set_result(None)
        await asyncio.gather(*tasks)
        self.assertEqual(order, list("bcb"))


class Credentials(unittest.TestCase):
    def test_reused_worker(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(access, "OWNER", "google:1"), \
                ThreadPoolExecutor(1) as pool, patch.object(media, "TMP", tmp):
            jar = Path(tmp, "fixture")
            jar.write_text(".youtube.com\tTRUE\t/\tTRUE\t0\tSID\tfixture\n")
            keys = []
            with patch.object(media, "COOKIES_FILE", str(jar)):
                for user in ("google:1", "google:2", "google:1"):
                    with access.caller(user, jar):
                        _, result = access.submit(pool, media._session_for, "https://youtu.be/abcdefghijk").result()
                        self.assertEqual(bool(result), user == "google:1")
                        keys.append(access.scoped("video"))
                        media.cleanup("job")
            self.assertEqual(keys[0], keys[2])
            self.assertNotEqual(keys[0], keys[1])
            self.assertFalse(pool.submit(access.authenticated).result())


class Privacy(unittest.TestCase):
    def test_policy(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(transcript_cache, "PATH", tmp+"/db"), \
                patch.object(media, "probe", side_effect=lambda *a, **kw: dict(
                    video_key="Youtube:x", availability="public", duration=70)), \
                patch.object(media, "download_audio", return_value="fake"), \
                patch.object(pipeline.deepgram, "transcribe", side_effect=lambda *a: {
                    "segments": [{"start": 1, "end": 2, "text": "hello"}]}) as paid:
            def run(user, policy, **kwargs):
                with access.caller(user, None), patch.object(access, "POLICY", policy):
                    return pipeline.transcribe_cached("url", "job", **kwargs)
            run("a", "private")
            self.assertTrue(run("a", "private")["cached"])
            self.assertNotIn("cached", run("b", "private"))
            run("a", "public")
            self.assertTrue(run("b", "public")["cached"])
            with patch.object(transcript_cache, "put") as write:
                self.assertNotIn("cached", run("b", "disabled"))
                write.assert_not_called()
            self.assertEqual(paid.call_count, 4)
            self.assertEqual(run("a", "private", start=10, end=20)["segments"][0]["start"], 11)
            with patch.object(media, "probe", side_effect=media.UserError("revoked")):
                with self.assertRaises(media.UserError):
                    run("a", "private")

    def test_session_and_model(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(access, "OWNER", "a"), \
                patch.object(access, "POLICY", "public"):
            jar = Path(tmp, "jar")
            keys = []
            for token in ("first", "second"):
                jar.write_text(token)
                with access.caller("a", jar):
                    keys.append(transcript_cache.key("Youtube:x", None, public=True))
            self.assertNotEqual(*keys)
            self.assertNotIn(transcript_cache.key("Youtube:x", None, public=True), keys)
            original = transcript_cache.key("x", None)
            with patch.object(pipeline.deepgram, "DIARIZE", not pipeline.deepgram.DIARIZE):
                self.assertNotEqual(original, transcript_cache.key("x", None))

    def test_disabled_vectors(self):
        with patch.object(access, "POLICY", "disabled"), patch.object(embeddings, "_db") as db, \
                patch.object(embeddings, "_request", return_value=([[1]], 1)):
            self.assertEqual(embeddings.embed_lines(["example"]), [[1]])
            db.assert_not_called()


class Logging(unittest.TestCase):
    def test_sensitive_markers(self):
        marker = "SECRET-marker"
        response = Mock(status_code=400)
        response.json.return_value = {"err_msg": marker}
        self.assertNotIn(marker, str(deepgram._error(response, None)))
        with self.assertLogs("transcribe-mcp", "INFO") as logs:
            media.step("id", "read details", marker)
            media._failure(Exception(marker), "https://youtube.com/" + marker, False, False)
        self.assertNotIn(marker, str(logs.output))
        with patch.dict("os.environ", MCP_JWT_SIGNING_KEY="example"), access.caller(marker, None):
            self.assertNotIn(marker, access.pseudonym())

    def test_rotation(self):
        for file in ("release.ps1", "docker-compose.yml"):
            for key in ("max-size", "max-file"):
                self.assertIn(key, Path(file).read_text())


class Deployment(unittest.TestCase):
    def test_candidate(self):
        script = Path("release.ps1").read_text()
        steps = ["$previous = Invoke-Engine container inspect", "Invoke-Engine tag $previous $recovery",
                 "Invoke-Engine @probe", "Invoke-Engine @create", "Invoke-Engine stop $old",
                 "Wait-Healthy $new", "sh /app/smoke.sh", "Publish-Extractor $manifest",
                 "Cutover failed.", "Invoke-Engine start $old", "Wait-Healthy $old $previous"]
        # A no-op network migration also checks the existing service before cutover.
        position = 0
        for step in steps:
            position = script.index(step, position) + len(step)
        docker = Path("Dockerfile").read_text()
        self.assertIn("--network=none", docker)
        self.assertIn("pip check", docker)
        self.assertIn("lock=extractor.lock", docker)
        self.assertIn("lock=extractor.approved.lock", docker)
        self.assertTrue(all("==" in line for line in Path("extractor.lock").read_text().splitlines()))

    def test_branch_and_data(self):
        for file in ("build.bat", "deploy.bat", "run.bat", "update.bat"):
            script = Path(file).read_text()
            self.assertNotIn(" main", script)
            self.assertNotIn("volume rm", script)
        self.assertIn("refs/heads/%%b", Path("deploy.bat").read_text())
        script = Path("release.ps1").read_text()
        self.assertIn("'transcribe-mcp-data'", script)
        self.assertIn("'transcribe-mcp-auth-data'", script)
        self.assertIn("${volume}:/data", script)
        self.assertIn("'cookies.auth.txt'", script)


class Workload(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_offload_holds_capacity(self):
        gate = admission.Admission(1, 0, 1)
        done = asyncio.Event()

        async def pending(*args):
            await done.wait()

        async def request():
            async with gate.slot("a"):
                await admission.offload(None)

        with patch("asyncio.to_thread", pending):
            task = asyncio.create_task(request())
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(gate.running, 1)
            done.set()
            for _ in range(4):
                await asyncio.sleep(0)
            self.assertEqual(gate.running, 0)

    def test_partial_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(media, "TMP", tmp):
            def failed(url, selection, tag):
                Path(tmp, tag + ".part").write_text("partial")
                raise OSError(28, "no space")
            with self.assertRaisesRegex(media.UserError, "Insufficient temporary storage"):
                media.with_cleanup(failed, "url", [], "job")
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_block_nonpublic_stream(self):
        with patch.object(media, "normalise_url", return_value="https://example.org"), \
                patch.object(media, "_video_stream", return_value=({}, {"url": "https://internal/"})), \
                patch.object(media, "is_public_host", return_value=False), patch.object(media, "_grab") as grab:
            with self.assertRaises(media.UserError):
                media.frames("url", [0], "test")
            grab.assert_not_called()


class Deadline(unittest.TestCase):
    def test_budget_carries_to_worker(self):
        with patch.object(media, "JOB_TIMEOUT_S", 5), patch("media.time.monotonic", return_value=100) as clock:
            with media.processing(), ThreadPoolExecutor(1) as pool:
                clock.return_value = 104
                self.assertEqual(access.submit(pool, media.remaining, 30).result(), 1)
                clock.return_value = 105
                with self.assertRaisesRegex(media.UserError, "Processing time"):
                    media.remaining(30)
            self.assertEqual(media.remaining(30), 30)

    def test_card(self):
        page = Path("static/card.html").read_text()
        self.assertNotIn("innerHTML", page)
        self.assertIn("!parsed.username && !parsed.password", page)
        self.assertIn("if (!isHttps(url)) return", page)
        self.assertIn("n.textContent = text", page)


class FrameIsolation(unittest.TestCase):
    def test_private_frame_requires_jar(self):
        from unittest.mock import MagicMock

        def extractor(options):
            ydl = MagicMock()
            ydl.__enter__.return_value = ydl
            if options.get("cookiefile"):
                ydl.extract_info.return_value = {"url": "https://cdn.example/image"}
            else:
                ydl.extract_info.side_effect = Exception("login required")
            return ydl

        with tempfile.TemporaryDirectory() as tmp, patch.object(access, "OWNER", "google:1"), \
                patch.object(media, "TMP", tmp), patch.object(media.yt_dlp, "YoutubeDL", extractor), \
                patch.object(media, "is_public_host", return_value=True), \
                patch.object(media, "_grab", return_value=b"fixture") as grab, \
                patch.object(media, "_summary", return_value={}):
            jar = Path(tmp, "fixture")
            jar.write_text(".youtube.com\tTRUE\t/\tTRUE\t0\tSID\tfixture\n")
            with patch.object(media, "COOKIES_FILE", str(jar)):
                with access.caller("google:1", jar):
                    self.assertEqual(media.frames("https://youtu.be/abcdefghijk", [1], "job")[1], [(1, b"fixture")])
                with access.caller("google:2", jar), self.assertRaises(media.UserError):
                    media.frames("https://youtu.be/abcdefghijk", [1], "other")
            grab.assert_called_once()
            self.assertEqual(list(Path(tmp).iterdir()), [jar])

    def test_invalid_time(self):
        for value in (float("inf"), "nan"):
            with self.assertRaises(media.UserError):
                media.parse_time(value)


class CookieStorage(unittest.TestCase):
    def test_snapshot_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(access, "OWNER", "google:1"), \
                patch.object(media, "TMP", tmp):
            path = Path(tmp, "fixture")
            path.write_bytes(b"# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tfixture\n")
            with access.caller("google:1", path), patch.object(media, "COOKIES_FILE", str(path)):
                path.write_bytes(b"rotated")
                _, copy = media._session_for("https://youtu.be/abcdefghijk")
                self.assertEqual(copy.encode(), b"# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tfixture\n")
                media.cleanup("job")
                with patch.object(access, "cookie_bytes", side_effect=OSError("full")):
                    with self.assertRaises(OSError):
                        media._session_for("https://youtu.be/abcdefghijk")
                self.assertEqual(list(Path(tmp).iterdir()), [path])
