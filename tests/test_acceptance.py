"""Release 1 final acceptance with synthetic media and provider responses."""
import asyncio
import errno
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import admission
import build_info
import deepgram
import embeddings
import media
import on_screen
import pipeline
import telemetry


class Identification(unittest.TestCase):
    def test_build_without_git_and_with_revision(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(build_info, "FILE", Path(tmp, "build-info.json")):
            script = shutil.copy(build_info.__file__, tmp)
            self.assertIsNone(build_info.identity()["build_date_utc"])
            for sha in ("", "invalid", "A"*40):
                subprocess.run([sys.executable, script], check=True, env=dict(os.environ, GIT_SHA=sha))
                info = build_info.identity()
                self.assertEqual(info["git_commit"], "a"*40 if len(sha) == 40 else None)
                self.assertTrue(info["build_date_utc"].endswith("Z"))
                self.assertEqual(json.loads(build_info.FILE.read_text()), info)
        with patch.dict(os.environ, DEPLOYMENT_ENV="private-marker"):
            self.assertEqual(build_info.environment(), "unknown")

    def test_frame_setting(self):
        for value in ("-1", "0", "nan", "inf"):
            result = subprocess.run([sys.executable, "-c", "import media"], capture_output=True,
                                    env=dict(os.environ, FRAME_DOWNLOAD_MAX_MB=value))
            self.assertIn(b"positive and finite", result.stderr)


class Counts(unittest.IsolatedAsyncioTestCase):
    async def test_waiting_and_cancellation(self):
        queue = admission.Admission(1, 1, 1)

        async def wait():
            async with queue.slot("second"):
                self.fail()

        async with queue.slot("first"):
            task = asyncio.create_task(wait())
            await asyncio.sleep(0)
            self.assertEqual((queue.running, queue.waiting), (1, 1))
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(queue.waiting, 0)
        self.assertEqual(queue.running, 0)


class Observations(unittest.TestCase):
    def test_transcription_attempt_and_hit(self):
        with (patch.object(media, "probe", side_effect=lambda *a, **k: dict(video_key="Youtube:demo")),
              patch.object(media, "download_audio", return_value=__file__) as audio,
              patch.object(pipeline.access, "POLICY", "private"),
              patch.object(pipeline.transcript_cache, "key", return_value="fixture"),
              patch.object(pipeline.transcript_cache, "get", side_effect=[None, {"speaker_count": 1}]),
              patch.object(pipeline.transcript_cache, "put"),
              patch.object(deepgram.requests, "post") as post):
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"results": {"utterances": [
                dict(start=0, end=1, transcript="Hello.", speaker=0)]}}
            for hit in (False, True):
                with telemetry.capture() as obs:
                    result = pipeline.transcribe_cached("https://example.org", "fixture")
                self.assertEqual(result["speaker_count"], 1)
                self.assertIs(obs["transcription_provider_called"], not hit)
                self.assertIs(obs["cache_hit"], hit)
            post.assert_called_once()
            audio.assert_called_once()

    def test_partial_diarization(self):
        rows = [dict(start=i, end=i+1, transcript="Example.", speaker=x)
                for i, x in enumerate([0, None, 1])]
        result = deepgram.shape({"results": {"utterances": rows}})
        self.assertIsNone(result["speaker_count"])
        self.assertNotIn("speaker", result["segments"][1])

    def test_embedding_attempt_and_fallback(self):
        matcher = on_screen.HybridMatcher(embeddings.embed_query, lambda texts: [[1.]])
        with patch.object(embeddings.requests, "post") as post:
            post.return_value.json.return_value = {"data": [{"index": 0, "embedding": [1.]}]}
            for status, method in [(503, "keyword"), (200, "meaning+keyword")]:
                post.return_value.status_code = status
                with telemetry.capture() as obs:
                    self.assertTrue(matcher.match("example", [{"text": "example"}]))
                self.assertTrue(obs["embedding_provider_called"])
                self.assertEqual(obs["matching_method"], method)
            with telemetry.capture() as obs:
                matcher.match("example", [])
                self.assertFalse(obs["embedding_provider_called"])
                self.assertIsNone(obs["matching_method"])


class Frames(unittest.TestCase):
    url = "https://example.org/video"

    def test_known_smaller_and_estimated(self):
        small = dict(url=self.url, filesize=90)
        large = dict(url=self.url, filesize=110)
        estimate = dict(url=self.url, filesize_approx=210)
        self.assertEqual(media._frame_format([small, estimate, large], 100), small)
        self.assertEqual(media._frame_format([estimate, large], 100), estimate)
        with self.assertRaisesRegex(media.UserError, "110 bytes"):
            media._frame_format([large], 100)
        with self.assertRaisesRegex(media.UserError, "No suitable"):
            media._frame_format([dict(small, vcodec="none"), dict(small, has_drm=True)], 100)

    def test_global_cap_destination_and_output(self):
        with (tempfile.TemporaryDirectory() as tmp, patch.object(media, "TMP", tmp),
              patch.object(media, "DOWNLOAD_MAX_MB", 10 / 1024**2),
              patch.object(media, "FRAME_DOWNLOAD_MAX_MB", 256), patch.object(media, "_ytdl") as fetch):
            fetch.return_value = {"title": "fixture"}
            with self.assertRaisesRegex(media.UserError, "no output file.*unknown"):
                media._download_video(self.url, "fixture")
            opts = fetch.call_args.args[1]
            self.assertEqual(opts["max_filesize"], 10)
            with patch.object(media, "is_public_host", return_value=False), self.assertRaisesRegex(
                    media.UserError, "destination"):
                list(opts["format"]({"formats": [{"url": self.url}]}))
            out = Path(tmp, "fixture.mp4")
            out.write_bytes(b"x"*11)
            with self.assertRaisesRegex(media.UserError, "11 bytes"):
                media._download_video(self.url, "fixture")
            self.assertFalse(out.exists())
            fetch.return_value = None
            with self.assertRaisesRegex(media.UserError, "download failed"):
                media._download_video(self.url, "fixture")

    def test_extractor_selects_smaller_video_offline(self):
        def extract(url, opts, *args, **kwargs):
            formats = [dict(url=self.url, format_id=str(size), ext="mp4", filesize=size,
                            height=size, vcodec="h264", acodec="none") for size in (90, 200)]
            with media.yt_dlp.YoutubeDL(opts) as ydl:
                result = ydl.process_ie_result(dict(id="test", title="Test", formats=formats),
                                               download=False)
            self.assertEqual(result["format_id"], "90")
            Path(media.TMP, "fixture.mp4").write_bytes(b"x"*90)
            return result

        with (tempfile.TemporaryDirectory() as tmp, patch.object(media, "TMP", tmp),
              patch.object(media, "is_public_host", return_value=True),
              patch.object(media, "FRAME_DOWNLOAD_MAX_MB", 100 / 1024**2),
              patch.object(media, "_ytdl", side_effect=extract)):
            self.assertEqual(Path(media._download_video(self.url, "fixture")).stat().st_size, 90)

    def test_sanitized_failures(self):
        for error, message in [(OSError(errno.ENOSPC, "marker"), "storage"),
                               (TimeoutError("marker"), "timed out"),
                               (Exception("Requested format is not available"), "No suitable")]:
            failure = str(media._frame_failure(error))
            self.assertIn(message, failure)
            self.assertNotIn("marker", failure)
        logger = media._QuietLogger()
        logger.debug("[download] File is larger than max-filesize (1234 bytes > 100 bytes)")
        self.assertEqual(logger.oversize, 1234)
