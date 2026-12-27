"""Create a single transfer file without a Git checkout, environment or data."""
import base64
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import zipfile

here = Path(__file__).resolve().parent
root = here.parents[1]
parent = "05bada55ccbf424eb263afb6ba732df09c9f8d63"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=root).decode().strip()


def snapshot():
    if git("branch", "--show-current") != "release/1-security-hardening" or git("rev-parse", "HEAD") != parent:
        raise RuntimeError("Review provenance before packaging a different revision")
    if (root / "extractor.approved.lock").exists():
        raise RuntimeError("Review the local extractor override before transfer")
    tracked = git("ls-files").splitlines()
    paths = {p for p in tracked if p.startswith(("tests/", "static/", "music_id/"))
             or "/" not in p and (p.endswith((".py", ".bat")) or p in {
                 ".dockerignore", ".gitignore", ".env.example", "entrypoint.sh", "smoke.sh",
                 "Dockerfile", "docker-compose.yml", "requirements.txt", "extractor.lock", "release.ps1"})}
    paths.update("""egress_guard.py storage-init.sh tests/test_cgroup_metrics.py tests/test_desktop_artifacts.py
tests/test_egress_guard.py tests/test_egress_pilot.py tests/test_release_evidence.py tests/isolated-workload.sh
tests/release_workload.py tests/retention_probe.py tests/staging-evidence.ps1 tests/staging-evidence-offline.ps1""".split())
    for folder, names in [
        ("desktop", "application.py cgroup_metrics.py common.ps1 mock.ps1 package.py rollback.ps1"),
        ("egress", "image-mock.ps1 image-offline.ps1 integration.py local.sh mock.ps1 package.py pilot.ps1 probe.py")]:
        paths.update("tests/" + folder + "/" + n for n in names.split())
    for path in paths:
        file = root / path
        if file.is_symlink() or file.resolve() != file.absolute() or file.stat().st_size > 2000000:
            raise ValueError(path)
    return {"source/" + p: (root / p).read_bytes() for p in paths}


def section(text, start, end):
    return text[text.index(start):text.index(end, text.index(start))]


def workload():
    d = root / "tests/desktop"
    app = (d / "application.py").read_text()
    app = app.replace("from cgroup_metrics import controller_metrics, resolve_controllers",
                      (d / "cgroup_metrics.py").read_text())
    app = app.replace('assert os.environ["DEPLOYMENT_ENV"] == "test" and port > 10000',
                      'assert os.environ["DEPLOYMENT_ENV"] == "test" and port == 8010')
    app = app.replace(section(app, '    provider = ThreadingHTTPServer', '    s._claims'), '''
    from types import SimpleNamespace
    def synthetic_post(url, **kw):
        assert kw["data"].read()
        return SimpleNamespace(ok=True, status_code=200, json=lambda: {"results": {"utterances": [
            dict(transcript="Lab audio.", speaker=0, start=0, end=1)]}})
    s.deepgram.requests = SimpleNamespace(post=synthetic_post, RequestException=requests.RequestException)
    import egress_guard
    egress_guard.verify()
    egress_guard.verify_process(Path("/proc/self/status").read_text())
    egress_guard.verify_process(subprocess.check_output(["cat","/proc/self/status"],text=True))
    (data / "child-verified").write_text("ok")
''')
    app = app.replace('host="127.0.0.1", port=port, log_level=', 'uds="/tmp/fixture.sock", log_level=')
    app = app.replace('def call(tool', '''
# Only the synthetic driver uses a Unix socket. No IP allow rule for the fixture.
def local_connection(address, *args, **kwargs):
    import socket
    assert address == ("127.0.0.1", 8010)
    client = socket.socket(socket.AF_UNIX)
    client.settimeout(5)
    client.connect("/tmp/fixture.sock")
    return client

if sys.argv[1] != "serve":
    import urllib3.util.connection
    urllib3.util.connection.create_connection = local_connection

def call(tool''')
    app = app.replace('            assert used >= 2 * size * 1024**2', """
            until = time.monotonic() + 20
            while used < 2 * size * 1024**2:
                if time.monotonic() >= until:
                    raise RuntimeError("queue overlap not reached")
                time.sleep(.1)
                used = sum(p.stat().st_blocks * 512 for p in scratch.glob("*.part"))""")
    return app.encode()


def make():
    files = snapshot()
    source_id = hashlib.sha256(b"".join(k.encode()+b"\0"+hashlib.sha256(files[k]).digest()
                                        for k in sorted(files))).hexdigest()
    files["lab.py"] = workload()
    files["inspect_lab.py"] = (here / "inspect_lab.py").read_bytes()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        for key, value in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(key), value, compress_type=zipfile.ZIP_DEFLATED)
    binary = archive.getvalue()
    common = (root / "tests/desktop/common.ps1").read_text()
    release = (root / "release.ps1").read_text()
    cut = section(release, '    if ($old) { Invoke-Engine tag $previous', '# Explicit tunnel recreation').rstrip()
    cut = cut.removesuffix("}").rstrip()
    cut = cut.replace("""'-p',"127.0.0.1:${port}:8010",'--restart','unless-stopped'""","""'--restart','no'""")
    cut = cut.replace(section(cut,"        if ($names -ccontains","        Invoke-Engine tag $candidate"),
                      """        if ($fault) { $script:reached = $true; throw 'Simulated post-health smoke rejection.' }
""").replace('        if ($Mode -eq \'Update\') { Publish-Extractor $manifest }','')
    cut = cut.replace("    $new = Invoke-Engine @create", "    $new = Get-LabId (Invoke-Engine @create)")
    cut = cut.replace("    } catch {", "    } catch {\n        Write-Failure $_ $new cutover")
    if any(word in cut for word in ("' -p'", "'-p'", "reelsense-server", "unless-stopped", "Connect-Origin")):
        raise ValueError("cutover drift")
    helpers = (section(common, "function Log-Lab", "function Wait-Healthy") +
               section(common, "function Show-Metrics", "$null = New-Item -ItemType Directory -Path $work") +
               section(release, "function Get-ImageId", "function Wait-Healthy"))
    helpers = helpers.replace('__ROLLBACK__', '')
    # Driver lives outside the build context. The original release.ps1 is included verbatim.
    driver = (here / "verify.ps1").read_text()
    for key, value in dict(HELPERS=helpers, CUTOVER=cut, SOURCE=source_id, PARENT=parent,
                           GUARD=section(release, "    $guard = @(", "    # Exercise the real entrypoint"),
                           ZIPHASH=hashlib.sha256(binary).hexdigest(),
                           PAYLOAD=base64.encodebytes(binary).decode()).items():
        driver = driver.replace("__"+key+"__", value)
    return driver.replace("\n", "\r\n").encode("ascii"), source_id


if __name__ == "__main__":
    package, fingerprint = make()
    Path(sys.argv[1]).write_bytes(package)
    print("source", fingerprint, "transfer", hashlib.sha256(package).hexdigest())
