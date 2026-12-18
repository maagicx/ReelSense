import os
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess
import sys
import tempfile

import media
import preflight
from music_id import apple, spotify


class Budget(unittest.TestCase):
    def test_retry_skips_sleep_and_request_if_expiring(self):
        with patch.object(media, "JOB_TIMEOUT_S", 1), media.processing(), \
                patch("media.time.sleep") as sleep, patch.object(spotify.requests, "request") as request:
            request.return_value.status_code = 500
            with self.assertRaisesRegex(media.UserError, "time limit"):
                spotify._request("GET", "https://example.org/")
            self.assertEqual(request.call_count, 1)
            self.assertLessEqual(request.call_args.kwargs["timeout"], 1)
            sleep.assert_not_called()

    def test_expired_lookup_never_contacts_provider(self):
        with patch("media.time.monotonic", return_value=0) as clock, media.processing(), \
                patch.object(apple.requests, "get") as get:
            clock.return_value = media.JOB_TIMEOUT_S + 1
            with self.assertRaises(media.UserError):
                apple._search("fixture", 1)
            get.assert_not_called()

    def test_late_extractor_result(self):
        with patch("media.time.monotonic", return_value=0) as clock, media.processing(), \
                patch.object(media.yt_dlp, "YoutubeDL") as ydl:
            def advance(*args, **kwargs):
                clock.return_value = media.JOB_TIMEOUT_S + 1
                return {}
            ydl.return_value.__enter__.return_value.extract_info.side_effect = advance
            with self.assertRaisesRegex(media.UserError, "time limit"):
                media._ytdl("https://example.org/", {}, "t")


class Launch(unittest.TestCase):
    def test_missing_config_fails_before_server(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            preflight.validate()

    def test_application_preflight_offline(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, FASTMCP_HOME=home, AUTH_PROVIDER="google", AUTH_CLIENT_ID="fixture",
                       AUTH_CLIENT_SECRET="fixture", ALLOWED_USERS="fixture@example.org",
                       DEEPGRAM_API_KEY="fixture", MCP_JWT_SIGNING_KEY="x"*40,
                       PORT="8010", CONCURRENCY="2", FRAME_DOWNLOAD_MAX_MB="256", DOWNLOAD_MAX_MB="512", PUBLIC_URL="https://example.org")
            code = """
from unittest.mock import patch
import tempfile
import preflight
with tempfile.TemporaryFile() as f, patch.object(tempfile, "TemporaryFile", return_value=f):
    preflight.validate()
    assert preflight.display_settings().endswith("concurrency=2 download_MiB=512 frame_MiB=256.0")
"""
            subprocess.run([sys.executable, "-c", code], env=env, timeout=30, check=True)

    def test_manifest_matches_lock_packages(self):
        with patch.object(preflight, "version", return_value="1.2.3"):
            pins = list(preflight.extractor_versions())
        self.assertEqual(pins[0], "yt-dlp[default,curl-cffi]==1.2.3")
        self.assertEqual(len(pins), len(Path("extractor.lock").read_text().splitlines()))
        self.assertIn("curl-cffi==1.2.3", pins)

    def test_staging_files_ignored(self):
        for name in (".dockerignore", ".gitignore"):
            ignored = Path(name).read_text().splitlines()
            self.assertIn("cookies.auth.txt", ignored)
            self.assertIn("cookies.txt", ignored)
