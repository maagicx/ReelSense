"""Shared export filtering. Runs with dropped privileges and stdlib only."""
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from urllib.parse import urlsplit


# One export. These are domain boundaries, never substring or user rules.
SITES = {"youtube.com": "youtube", "instagram.com": "instagram",
         "tiktok.com": "tiktok", "itv.com": "itv",
         "bbc.co.uk": "bbc", "bbc.com": "bbc"}


YOUTUBE_SESSION = frozenset(b"""
SID HSID SSID APISID SAPISID SIDCC LOGIN_INFO
__Secure-1PSID __Secure-3PSID __Secure-1PAPISID __Secure-3PAPISID
__Secure-1PSIDTS __Secure-3PSIDTS __Secure-1PSIDCC __Secure-3PSIDCC
""".split())


def site(host):
    host = host.lower()
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*", host):
        return None
    for domain, platform in SITES.items():
        if host == domain or host.endswith("." + domain):
            return platform
    return None


def target_site(target):
    try:
        parts = urlsplit(target)
        if parts.scheme != "https" or parts.port not in (None, 443) or parts.username is not None:
            return None
        if not parts.hostname or parts.netloc.lower() not in (parts.hostname, parts.hostname + ":443"):
            return None
        return "youtube" if parts.hostname == "youtu.be" else site(parts.hostname)
    except ValueError:
        return None


def filtered_jar(lines, platform=None):
    """Retain domain and path scope. Never allow exported cookies over HTTP."""
    rows = []
    for line in lines:
        line = line.rstrip(b"\r\n").removeprefix(b"#HttpOnly_")
        if not line or line.startswith(b"#"):
            continue
        fields = line.split(b"\t")
        host = fields[0].decode("ascii", "replace").removeprefix(".")
        family = site(host)
        if not family or (platform and family != platform):
            continue
        # Reject before yt-dlp can echo a malformed Netscape line to stderr.
        if len(fields) != 7:
            raise ValueError("Invalid session file.")
        host, domain, path, secure, expires, name, value = fields
        if family == "youtube" and name not in YOUTUBE_SESSION:
            continue
        if (domain != (b"TRUE" if host.startswith(b".") else b"FALSE")
                or secure not in (b"TRUE", b"FALSE") or not path.startswith(b"/")
                or not re.fullmatch(rb"[0-9]{0,16}", expires)
                or not name or not re.fullmatch(rb"[!-~]+", path + name + value)):
            raise ValueError("Invalid session file.")
        fields[3] = b"TRUE"
        rows.append(b"\t".join(fields))
    if not rows:
        return b""
    return b"# Netscape HTTP Cookie File\n" + b"\n".join(rows) + b"\n"


def check_scratch():
    directory = Path("/scratch")
    info = directory.lstat()
    mounts = [line for line in Path("/proc/self/mountinfo").read_text().splitlines()
              if line.split()[4] == "/scratch"]
    if (len(mounts) != 1 or mounts[0].split(" - ")[1].split()[0] != "tmpfs"
            or not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700
            or info.st_uid != os.geteuid() or info.st_uid != 10001):
        raise ValueError("Cookie storage requires private application tmpfs")
    return directory


def prepare(source):
    directory = check_scratch()
    filtered = filtered_jar(source)
    if not filtered:
        return ""
    file = tempfile.NamedTemporaryFile(dir=directory, prefix=".session-", delete=False)
    try:
        with file:
            os.fchmod(file.fileno(), 0o600)
            file.write(filtered)
    except BaseException:
        Path(file.name).unlink(missing_ok=True)
        raise
    return file.name


if __name__ == "__main__":
    try:
        print(prepare(sys.stdin.buffer))
    except Exception:
        sys.exit("Cannot prepare private platform sessions. Check export and scratch storage.")
