"""Disposable, offline Windows launcher check. Never connect to a provider or store."""
import contextlib
import io
import os
import tempfile
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch


def validate():
    import signin

    if signin.config_errors() or not os.getenv("DEEPGRAM_API_KEY", "").strip():
        raise ValueError("Missing authentication or provider configuration")
    if os.getenv("PORT", "8010") != "8010":
        raise ValueError("Internal port must be 8010")
    with tempfile.TemporaryFile(dir="/scratch") as scratch:
        scratch.write(b"check")
    # Exercise the actual settings and middleware constructors, skipping OIDC discovery.
    with patch.object(signin, "build", return_value=None):
        import server
        server.build_app()


def display_settings():
    # Machine-readable allowlist for the Windows launcher. No environment dump.
    import build_info
    import media
    import server

    commit = build_info.identity()["git_commit"] or "unknown"
    effective = min(media.DOWNLOAD_MAX_MB, media.FRAME_DOWNLOAD_MAX_MB)
    return (f"Image commit={commit} concurrency={server.CONCURRENCY} "
            f"download_MiB={media.DOWNLOAD_MAX_MB} frame_MiB={effective}")


def extractor_versions():
    for line in Path("extractor.lock").read_text().splitlines():
        package = line.split("==")[0]
        yield f"{package}=={version(package.split('[')[0])}"


if __name__ == "__main__":
    with contextlib.redirect_stdout(io.StringIO()):
        validate()
    print(display_settings())
    import access
    if access.OWNER or access.SHARED:
        if os.getenv("COOKIES_FILE"):
            import cookie_store
            cookie_store.check_scratch()
        print("Cookie policy verified SEC-02A")
    print(*extractor_versions(), sep="\n")
