"""Read the Linux cgroups of this process. Embedded in both Desktop labs."""
import os
import re
from pathlib import Path, PurePosixPath


def _mount_path(value):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), value)


def _read(path):
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None


def _member_here(folder):
    # In a rebased mount namespace mountinfo and cgroup may use different
    # roots. Never accept a guessed mount root based on file presence alone.
    for file in ("cgroup.procs", "tasks"):
        try:
            with (folder / file).open(encoding="ascii") as stream:
                return any(line.strip() == str(os.getpid()) for line in stream)
        except OSError:
            continue
    return False


def resolve_controllers(membership, mountinfo):
    groups = {}
    for line in membership.splitlines():
        hierarchy, names, path = line.split(":", 2)
        for name in (names.split(",") if names else ["unified"] if hierarchy == "0" else []):
            groups[name] = PurePosixPath(path)
    mounts = []
    for line in mountinfo.splitlines():
        left, sep, right = line.partition(" - ")
        fields, fs = left.split(), right.split()
        if not sep or len(fields) < 6 or len(fs) < 3 or fs[0] not in ("cgroup", "cgroup2"):
            continue
        root = PurePosixPath(_mount_path(fields[3]))
        target = Path(_mount_path(fields[4]))
        names = set(fs[2].split(",")) if fs[0] == "cgroup" else {"unified"}
        mounts.append((root, target, names))

    result = {}
    for controller in ("memory", "cpu", "pids"):
        # An explicit v1 assignment wins even when the host also has 0::.
        name = controller if controller in groups else "unified"
        member = groups.get(name)
        version = "v2" if name == "unified" else "v1"
        if not member or not member.is_absolute() or ".." in member.parts:
            raise RuntimeError(f"{controller}: invalid or missing cgroup membership")
        candidates = []
        for root, target, names in mounts:
            if name not in names or not target.is_absolute():
                continue
            if member.is_relative_to(root) and ".." not in root.parts:
                folder = target / member.relative_to(root)
                if folder.is_dir():
                    candidates.append((2, len(root.parts), folder))
            # Accept a namespace-relative path or directly mounted leaf only
            # when this process actually belongs to that directory.
            if not candidates:
                for fallback in (target / member.relative_to("/"), target):
                    if _member_here(fallback):
                        candidates.append((1, 0, fallback))
                        break
        if not candidates:
            raise RuntimeError(f"{controller}: no matching {version} controller mount for this process")
        result[controller] = (version, max(candidates)[2])
    return result


def _number(raw, allow_max=False):
    if allow_max and raw == "max":
        return "max"
    return int(raw) if raw and raw.isdecimal() else None


def _fields(path):
    return {pair[0]: _number(pair[1]) for row in (_read(path) or "").splitlines()
            if len(pair := row.split()) == 2}


def controller_metrics(controllers):
    mem_v, mem = controllers["memory"]
    cpu_v, cpu = controllers["cpu"]
    pid_v, pids = controllers["pids"]
    expected = {"memory.max": 6 * 1024**3, "pids.max": 256, "cpu_cores": 4}
    if mem_v == "v1":
        oom = _fields(mem / "memory.oom_control")
        memory = {
            "memory.max": _number(_read(mem / "memory.limit_in_bytes")),
            "memory.current": _number(_read(mem / "memory.usage_in_bytes")),
            "memory.peak": _number(_read(mem / "memory.max_usage_in_bytes")),
            "memory.failcnt": _number(_read(mem / "memory.failcnt")),
            "memory.oom_control.under_oom": oom.get("under_oom"),
            "memory.oom_control.oom_kill": oom.get("oom_kill"),
            "memory.oom_control.oom_kill_disable": oom.get("oom_kill_disable"),
        }
        safety = ["memory.oom_control.under_oom", "memory.oom_control.oom_kill"]
    else:
        events = _fields(mem / "memory.events")
        memory = {k: _number(_read(mem / k), k == "memory.max")
                  for k in ("memory.max", "memory.current", "memory.peak")}
        safety = ["memory.events.oom", "memory.events.oom_kill"]
        memory.update({"memory.events." + k: events.get(k) for k in ("oom", "oom_kill", "max")})

    if cpu_v == "v1":
        quota = _read(cpu / "cpu.cfs_quota_us")
        quota = "max" if quota == "-1" else quota
        period = _read(cpu / "cpu.cfs_period_us")
    else:
        pair = (_read(cpu / "cpu.max") or "").split()
        quota, period = pair if len(pair) == 2 else (None, None)
    quota, period = _number(quota, True), _number(period)
    cores = None if not period or quota is None else "max" if quota == "max" else quota / period
    limits = {"cpu_quota_us": quota, "cpu_period_us": period, "cpu_cores": cores,
              "pids.max": _number(_read(pids / "pids.max"), True),
              "pids.current": _number(_read(pids / "pids.current")),
              "pids.peak": _number(_read(pids / "pids.peak")),
              "pids.events.max": _fields(pids / "pids.events").get("max")}
    safety.append("pids.events.max")
    values = {**memory, **limits}
    review = [k for k in safety if values[k] is None]
    for k in safety:
        if values[k] is not None:
            expected[k] = 0
    # Reclaim may satisfy an allocation after a limit hit. Neither counter
    # identifies a kill. Report pressure separately for operator review.
    if mem_v == "v1" and memory["memory.failcnt"] != 0:
        review.append("memory.failcnt")
    errors = [f"{k} expected={v} actual={values[k]}" for k, v in expected.items() if values[k] != v]
    return [{"controllers": {"memory": mem_v, "cpu": cpu_v, "pids": pid_v}},
            memory, limits, {"review": review}], errors
