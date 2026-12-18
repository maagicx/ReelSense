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


def extractor_versions():
    for line in Path("extractor.lock").read_text().splitlines():
        package = line.split("==")[0]
        yield f"{package}=={version(package.split('[')[0])}"


if __name__ == "__main__":
    with contextlib.redirect_stdout(io.StringIO()):
        validate()
    print(*extractor_versions(), sep="\n")
