# SEC-01 integrated verification package v2 — 27 December 2026

**AI-Agent v2 passed on 27 December 2026.** This is an isolated test of unpublished development work. It does not approve deployment. The previously accepted network pilot exercised a different image.

## V2 acceptance

Operator-reported run `rs-integrated-f80ba4d42b2642c89de99128a3113323` passed. The 86 local build inputs match the v2 archive byte for byte. The source hash below matches the operator's report. The published parent alone cannot identify this build.

| Exercise | Result |
| --- | --- |
| Startup and privilege checks | Passed installation and verification refusal cases, UID 10001, capability removal for reaper, application and child processes. |
| Network and service | Passed dual-stack private destination denials, DNS, local health, simulated tunnel and public media and TLS connectivity. |
| Lifecycle | Restart, recreation, storage persistence, simulated legacy recovery and guarded recovery passed. |
| Concurrent workload | Passed with 1,670,668,288 bytes peak memory (1,593.27 MiB) and 1,493,172,224 bytes scratch (1,424 MiB). Zero OOM kills, memory limit hits, PID limit events and unexpected restarts. Keep current limits. Scratch contributes to memory use. |
| Route review | 24 Windows routes and 7 Docker subnets examined. No additional REELSENSE_DENY_CIDRS entries indicated. Reassess after VPN, route or translation changes. |
| Isolation | All six existing services unchanged and disposable cleanup verified. |

This closes integrated disposable verification on AI-Agent. The synthetic legacy predecessor, injected rejection, simulated connector and public HTTPS probes do not establish live Entra continuity, real Cloudflare routing or authenticated provider behaviour. No Compose deployment was exercised. No rerun needed for the same evidence.

## AI-Agent v1 and v2 correction

On Docker Desktop 29.10.2 with cgroup v1 the operator reported both image builds succeeded, 24 active non-default Windows routes and 7 Docker subnets required zero additional exclusions for review. No REELSENSE_DENY_CIDRS additions are indicated by that snapshot. All three refusal tests passed. The application was running on port 8010, OOM was false and restarts were zero. The simulated tunnel helper crashed before it could send the HTTP request. Exit 1. All six existing services remained unchanged and disposable cleanup succeeded.

V2 renames the helper to check_http to preserve the http.client module. The runner banner and embedded checksum changed. Byte comparison of the archives found only inspect_lab.py changed. Both packages were dispatched against the same isolated HTTP server on port 8010, simulating only the Docker marker. V1 reproduced the AttributeError and v2 returned HEALTH_OK. The successful v2 run above supersedes this partial result.

## Transfer

Copy only `C:\ReelSense-test\ReelSense-Integrated.ps1` to a writable folder on AI-Agent. It contains its own compressed source, tests and Windows runner. No checkout, live environment file, Python installation, cookies, API keys or account data are needed. Docker needs internet access for base images, Debian packages, pinned Python dependencies and the public fixture. Run with local Desktop access and the normal Windows execution policy. Do not enable host networking or change Desktop settings.

| Identity | Value |
| --- | --- |
| Transfer SHA-256 | `15d8034f64b55321a5f8971ed5db4c914fac98ab8cf1debd07139bd031c30db9` |
| Source SHA-256 | `f7fccbbc89a87e7da58172fc4497701a6357cbad1f83c26ff6d907b8e26e4308` |
| Git parent only | `05bada55ccbf424eb263afb6ba732df09c9f8d63` |

The source hash covers the sorted build input names prefixed with source/, each followed by a NUL and the binary SHA-256 of its file contents. The package builder includes the allowlisted working-tree files, including the untracked firewall implementation, without Git history, local settings or data. The actual Dockerfile runs unchanged. The images use an empty GIT_SHA so build-info.json must contain a null git_commit. The runner checks the reelsense.snapshot label, logs immutable image IDs, build times and the parent, and creates distinct role labels over the same source. Dependency downloads and build cache mean image IDs can differ between engines. The outer file hash covers both the build inputs and the test adapters. Regenerate after any source changes.

## Operator commands

Use a quiet window, no other release activity, enough build storage and at least 4 GiB free VM RAM. Container isolation cannot reserve capacity or prevent contention. Record normal service availability before, during and after. The six named services must already be running. Do not use -EmptyDesktop on AI-Agent.

```powershell
Set-Location C:\ReelSense-test
$file = '.\ReelSense-Integrated.ps1'
$expected = '15d8034f64b55321a5f8971ed5db4c914fac98ab8cf1debd07139bd031c30db9'
if ((Get-FileHash $file -Algorithm SHA256).Hash -ne $expected) { throw 'Transfer mismatch' }
powershell.exe -NoProfile -NonInteractive -File $file -ShowRoutes
$rc = $LASTEXITCODE
"Exit code $rc"
$report = Get-ChildItem .\rs-integrated-*.txt | Sort-Object LastWriteTime -Descending | Select-Object -First 1
$report.FullName
Get-Content -LiteralPath $report.FullName
```

Review the report before sharing. Only the newly generated rs-integrated report is needed. Keep the LOCAL ONLY route lines private. Exit 0 requires all selected checks, unchanged service snapshots and verified cleanup. Exit 2 requires review of routes or missing resource evidence. Other nonzero results require investigation of the failed phase. A simulated rejection during each rollback is expected. A validation-only report is never runtime evidence. Do not lower limits or relax policy after a failure.

## Evidence boundaries

- Windows snapshots compare container and image IDs, states, start times, restart counts and network membership. No live container exec, network joins, published ports, persistent service data, service reconfiguration or Desktop changes. Only the synthetic lab containers receive the candidate's own installation privileges. Docker administrators remain trusted.
- Preflight covers missing NET_ADMIN, malformed policy and a stopped disposable clone with a deliberately retained capability bounding set. The verification fault must reach storage setup and prevent the command from running. Normal entrypoint startup must then pass. The service uses the real server command, a synthetic Google configuration and disposable credentials without signing anyone in.
- An internal dual-stack bridge hosts a separate controlled TCP listener and simulated connector. Positive controls must reach both IP families. Guarded attempts must increment the denial counter and leave no extra accepted connection. The health-only UID and peer both require HTTP ok. Private sink tests do not require public IPv6 connectivity.
- Check the reaper and server process status, UID 10001 storage marker, restart, replacement and rollback. The synthetic workload also checks the capabilities of its real child process. A separate Unix socket carries synthetic MCP workload traffic. Mock claims, media loading and provider response isolate cache, admission, FFmpeg, disconnect, resource and cleanup tests from paid operations. The policy is never loosened for the workload.
- The rollback adapter takes the launcher's cutover and recovery block, removes host publication and automatic restarts, uses lab IDs and injects a smoke rejection after health. The simulated legacy predecessor uses the same server code without the guard on the internal bridge only. It is not the published binary. Test both exact original ID restoration and a successful replacement, then repeat from a guarded predecessor. The lab exercises the transaction, not a live branch pull, real OAuth rollback or deployment of the original launcher.
- Only the public probe joins a separate outbound bridge. It exercises embedded DNS over UDP/TCP, Entra discovery, TLS connectivity to Deepgram and Voyage, bounded anonymous YouTube download and FFmpeg decoding. No authenticated provider usage is established.
- The script removes owned containers, images/tags, networks, volume and extracted files in finally. Build cache and report remain. A forced process termination can bypass cleanup. Inspect by the exact run ID before taking any action. Never prune. Use `docker.exe --context desktop-linux ps -a --filter "label=reelsense.lab=$run"` and equivalent image, network and volume ls filters with the report's run ID.

## Local routes

No AI-Agent route inventory was supplied. The built-in exclusions already cover typical LAN, Docker private ranges, ULA, link-local, CGNAT and many special ranges. The package checks active Windows non-default routes and Docker IPAM subnets against the embedded policy. Only counts go into the report. -ShowRoutes prints candidates locally. Review on-link public prefixes, internal or VPN destinations, custom translation networks and public aliases with the operator. Broad VPN or Internet routes may merely carry public traffic. Never copy all candidates into REELSENSE_DENY_CIDRS indiscriminately. Routes can change with VPN state. An empty candidate list cannot rule out public relays or private destinations behind public addresses. No configuration change is made.

## Development checks

The embedded source passed 190 network-isolated tests. All four package tests passed, covering provenance, routes, namespace collisions and real loopback HTTP success and rejection. Windows PowerShell 5.1 validated archive extraction and mocked both successful and failing Docker lifecycles. A separate Linux cgroup v2 service verified the Unix socket workload with Docker-specific PID checks stubbed only for that local exercise. It completed all 12 jobs, rejected overflow and recovered from disconnects at 1,493,172,224 bytes of scratch and 1,671,376,896 bytes peak memory. Local Docker Desktop was unavailable. The Windows operator subsequently supplied the v2 result above.

### Reproducing the historical transfer

The packager and its four separate tests intentionally check the original branch and HEAD. They will reject a normal checkout after publication. Preserve the verified v2 transfer. For an exact historical reconstruction use a **fresh disposable Linux clone only** on release/1-security-hardening at parent 05bada55ccbf424eb263afb6ba732df09c9f8d63, overlay the reviewed candidate files without moving HEAD, preserve CRLF on batch files and LF elsewhere, and omit any local extractor override. The candidate files can be exported from the approved Git revision. Run `python3 -m unittest discover tools/guard-lab` and `python3 tools/guard-lab/package.py /tmp/ReelSense-Integrated.ps1` there. Check both digests above. The normal application suite is `python -m unittest discover tests`. Never substitute a later revision for the tested input or relabel a new package as v2.
