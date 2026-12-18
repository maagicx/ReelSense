"""Image identity. Only the build step reads a Git argument, never a .git directory."""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0-rc.1"
FILE = Path(__file__).with_name("build-info.json")


def revision(value):
    return value.lower() if re.fullmatch(r"[a-fA-F0-9]{40}", value or "") else None


def identity():
    try:
        data = json.loads(FILE.read_text(encoding="ascii"))
        stamp = datetime.strptime(data["build_date_utc"], "%Y-%m-%dT%H:%M:%SZ")
        return {"git_commit": revision(data.get("git_commit")),
                "build_date_utc": stamp.strftime("%Y-%m-%dT%H:%M:%SZ")}
    except (OSError, ValueError, TypeError, KeyError):
        return {"git_commit": None, "build_date_utc": None}


def environment():
    name = os.getenv("DEPLOYMENT_ENV", "").strip().lower()
    return name if name in {"production", "staging", "development", "test"} else "unknown"


if __name__ == "__main__":
    FILE.write_text(json.dumps({"git_commit": revision(os.getenv("GIT_SHA")),
                                "build_date_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}),
                    encoding="ascii")
