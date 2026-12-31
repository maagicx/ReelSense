# Release 1 operator checklist

> **Stock launchers only.** This guide applies to standalone deployments. A host with its own updater or image overlay needs its private runbook. Generic replacement can remove that overlay. Nothing here authorises a live change.

## Outbound policy

Before wider access, exercise an isolated deployment with synthetic content and no real credentials. Inventory yt-dlp and Deno extractor traffic, ffmpeg remote streams, ffprobe and local clip processing, TikTok pages, slides and profile images, card proxy fetches, and separate client-side card image loads. The same server also needs configured OAuth discovery and token endpoints, Deepgram, and enabled AudD, Voyage, Spotify and Apple endpoints. Cloudflared is a separate container.

1. On Linux, isolate the media workload on a dedicated bridge. Apply default-deny outbound rules before starting it. Cover forwarded traffic (DOCKER-USER for Docker's iptables backend or an equivalent forward hook for nftables), host INPUT and the workload namespace OUTPUT for loopback. Preserve established replies, local health checks and DNS only to the designated resolver. Restrict new connections to required public web destinations. Deny both address families for host addresses including public aliases, bridge peers, LAN, VPN, metadata, link-local, reserved and other non-public ranges. Cover translated addresses and proxy routes. Keep private identity services separate from downloader access.
2. Windows and Compose candidates now enforce policy in the container network namespace. Review [runtime boundaries](../SECURITY.md#runtime-boundaries) before any replacement. Check additional local routes and public aliases. Use a separate boundary if these risks cannot be controlled with destination filtering.
3. After recreation test a controlled public download and HTTPS redirect, extractor-selected stream, manifest segment, thumbnail and subprocess fetch against synthetic IPv4 and IPv6 sinks. Include changed DNS answers and host aliases. Require zero internal sink connections, public success, unchanged sign-in and healthy service. Record firewall counters, effective routes and image IDs. Repeat after restart. Mocks cannot certify this.

## Configuration and migration

These are starting values. Confirm CPU, memory and disk headroom on the Linux host or Docker Desktop VM. Use plain unquoted values in Windows environment files. The Windows launcher requires PowerShell 5.1 or later with local scripts permitted, curl.exe and Docker Desktop Linux containers. Run from a trusted local checkout. Keep the same checkout for update and deployment. Run deployments serially.

Windows accepts positive decimal CPU counts from 0.01 with at most four integral and three fractional digits, PID counts of one to seven digits, log counts of one to three digits and positive integer sizes of up to seven digits with lowercase k, m or g suffixes. Use no leading zeros except for fractional CPU values. Memory must be at least 6m and scratch smaller than memory. Empty, duplicate, unknown and malformed RS_ settings fail. Omitted keys receive the table defaults. Docker applies additional host limits during preflight. For Compose, check the values separately and run `docker compose config --quiet` before replacement. The Windows transaction does not wrap direct Compose commands.

| Setting | Default | Effect |
|---|---|---|
| RS_CPUS | 4 | CPU ceiling |
| RS_MEMORY | 6g | Total memory including tmpfs use |
| RS_PIDS | 256 | Process and thread ceiling |
| RS_SCRATCH | 2g | Disposable RAM-backed /scratch, separate from /data |
| DOWNLOAD_MAX_MB | 512 | yt-dlp source cap. Converted audio has a separate 200 MiB limit |
| FRAME_DOWNLOAD_MAX_MB | 50 | Whole-video frame fallback in MiB, capped by DOWNLOAD_MAX_MB. 256 is an example override |
| DOWNLOAD_TIMEOUT_S | 900 | Download progress deadline in seconds |
| JOB_TIMEOUT_S | 1800 | Cooperative processing budget in seconds |
| CONCURRENCY | 2 | Existing worker setting now also limits active media and lookup calls |
| MAX_WAITING | 10 | Total waiting calls |
| MAX_OUTSTANDING_PER_USER | 4 | Active plus waiting per user |
| COOKIE_OWNER_ID | empty | Legacy single owner. Exact provider and subject. Mutually exclusive with shared mode |
| COOKIE_SHARED | 0 | Set 1 for all authorised Entra users. Requires private caching and dedicated accounts. See [B5](release-1-b5.md) |
| CACHE_POLICY | private | Optional public or disabled mode, described in README |
| RS_LOG_SIZE | 10m | Maximum Docker log file size |
| RS_LOG_FILES | 3 | Maximum server log files |

No schema change. Keep existing .env, .env.auth, cookies, provider registration, signing key, project directory and volume names. Add overrides individually. Windows staging uses .env.auth and only cookies.auth.txt. Windows production uses .env and cookies.txt. Both override COOKIES_FILE, including when the file is absent. Do not symlink one jar to the other. An older staging container with a production jar mount is refused as a rollback target. Retire that unsafe staging container separately after preserving its volume and confirming its identity. Container launchers select /scratch for temporary downloads. Do not put persistent paths there. Keep custom cache paths on persistent storage. Normal entrypoint maintenance deletes up to 500 expired rows per table immediately and hourly. Writes also prune. Manual ASGI launches bypass scheduled maintenance. Expiry does not erase backups or SQLite free pages.

Shared authenticated calls have a separate per-user, tenant and cookie fingerprint scope. Switching from anonymous or single-owner mode can cause cold misses. Existing rows age out under existing TTLs and become readable again by older code on rollback. Restrict access throughout migration. Changing a cookie file requires recreation. Disable mounts before rolling back to a version without owner enforcement. New cache misses may consume paid minutes. Switching branches alone leaves the running image and named volumes unchanged.

## Memory budget and load test

These are estimates for the supplied settings, independent of host specifications. A 2 GiB tmpfs is a shared ceiling, allocated on demand inside the 6 GiB memory limit. Two 512 MiB inputs use 1 GiB. At the existing 200 MiB converted-audio check per job, simultaneous sources and outputs could occupy 1,424 MiB, leaving 624 MiB for temporary fragments, clips, copies and other files. This is a planning example, not a guaranteed peak. Output checks occur after conversion. Multiple streams, retries or partial files can exhaust the mount first. At a full tmpfs, roughly 4 GiB remains within the memory ceiling for Python, cached results, Deno, ffmpeg, buffers, filesystem cache and other processes. Multipart uploads and base64 frames can duplicate data in memory. Check VM allocation, swap and other workloads separately.

1. Use an isolated Linux engine or Docker Desktop test VM with disposable volumes, synthetic identities and dummy keys. Disable outbound provider access. Record VM allocation, host load, image ID, limits and idle memory. Check `docker stats`, `df -h /scratch`, `/sys/fs/cgroup/memory.current`, `memory.peak`, `memory.events` and `pids.current` inside the test container where available. Sample once per second. Include tmpfs occupancy and peak RSS of children.
2. Generate local synthetic audio/video fixtures. With a test harness substituting local downloader inputs and mocked provider responses, run one job and then two simultaneously. Ramp source sizes from 64 to 256 to 512 MiB. Overlap conversion, frame fallback and upload buffering. Record peak and elapsed time, errors, process counts and health for each run. Repeat with ten waiting calls across distinct synthetic users and one overflow call.
3. On the disposable instance only, lower scratch to provoke ENOSPC. Exercise a stalled extractor, short processing deadline, disconnect, failed conversion and restart. Confirm worker slots recover, no orphan process or partial file remains, no OOM kill occurs at supported load and test OAuth state and usage counters survive. Recheck health and a new job. Record observed headroom before accepting concurrency. Reduce concurrency or source size first when memory is tight.
4. Verify job budgets on delayed mock DNS, streaming, retries and slow provider responses. The processing clock starts after admission. Progress hooks, direct subprocess timeouts, lookup sockets and retry waits use the remaining budget. DNS, in-flight reads, native extractor calls and child processes launched internally by yt-dlp may still outlast it. A client timeout does not kill a running job. Hard deadlines for an entire descendant tree need a separate execution boundary.

## Branch test procedure

1. Select the published branch `release/1-security-hardening`. Confirm `git branch --show-current`, `git status --short` and `git rev-parse HEAD` match the reviewed revision. Pause scheduled updates, drain active jobs and back up configuration, approved pins and the stopped data volume. Test restore on a disposable copy. Keep main unchanged until live review succeeds.
2. Run `python -m unittest discover tests` and, on Windows, `powershell.exe -NoProfile -File tests\release-offline.ps1`. The latter uses fake Docker and curl commands and disposable Windows files. Run these before any real launcher.
3. Use `build.bat auth` then `run.bat auth` for a separately authorised staging test. Confirm reelsense-server-auth, port 8011 and transcribe-mcp-auth-data. Test anonymous operation with only production cookies present, then use a synthetic staging jar. Check the mounted file path without printing cookie contents.
4. On the isolated engine, rehearse invalid RS_ values, missing image, invalid environment and an unavailable engine. Verify the original container ID and uptime are unchanged. The preflight runs Python with the candidate limits, no network and no data volume. It exercises settings, scratch writes and app construction with the OAuth factory mocked. Live identity-provider connectivity and credentials still need verification.
5. Deliberately point the mutable image tag at a different fixture image before testing failure. Force health failure and then smoke failure in separate rehearsals. Verify the original container ID, image ID, volume name, OAuth sign-in and usage records, and confirm the failed candidate did not replace approved pins. Exercise a successful refresh followed by an ordinary rebuild. Verify exact versions and downgrade refusal.
6. For a later approved release, `deploy.bat` fast-forwards the same named branch on origin and builds a candidate. `build.bat` and `run.bat` use the local checkout and local image respectively. Production uses port 8010 and transcribe-mcp-data. Compose retains the existing project and project-prefixed reelsense-data. Do not switch launch families. Verify /healthz, allowlist, Entra denial, MCP discovery, client cards, logs, rotation, cached results and the outbound checks above.

## Extractor approval and promotion

The [1.6.0 reference](extractor-review/2026-12-22.qualified.txt) has SHA256 `60360496a7ed851bb020ba1fdf74e884d17dbe2868752acc4b1c2d8175104333` with LF endings. Verify exact bytes when reproducing this set in a clean build. Preserve the prior override and never silently lower installed versions. A manifest records versions, not every image layer. Archive the verified image separately.

The stock launcher compares yt-dlp versions. It does not independently enforce the entire dependency set or prevent replacing a busy service. Check all resolved packages and companion constraints, require anonymous public extraction, and arrange an idle window. Do not enable legacy rollback for a guarded predecessor. A managed updater can have stricter rules.

Normal builds across both launch paths prefer the local ignored extractor.approved.lock over extractor.lock. A refresh explicitly requests a new candidate. The Windows update command is a live deployment. It runs offline build tests, preflight, health and live extraction smoke checks. After success it atomically saves the resolved extractor pins beside the scripts. A prior local lock is backed up as extractor.approved.lock.previous. Candidate failure retains the prior lock. Avoid concurrent builds or refreshes.

For human approval before deployment, leave scheduling off. Build a separate candidate using `docker build --build-arg YTDLP_BUILD=refresh-1 -t reelsense-server:candidate .` with a fresh token. Record image ID, registry digests, ffmpeg, Deno and `/app/resolved.txt`. Scan the image and dependencies. Test on a disposable instance with the same revision, including the separately authorised `smoke.sh` extractor check. Record the exact extractor pins in extractor.lock preserving extras. Reconcile or archive any local override explicitly before rebuilding. Verify the rebuilt manifest and health. Direct Compose refreshes do not write the Windows lock. Promote tested pins before further Compose builds. Keep tested images because base and apt inputs still move.

Windows compares the installed yt-dlp versions in both images before replacing an existing container. If an older release predates local lock promotion, recover its pins from the saved image first. For an intentional downgrade review both manifests, back up the local override, prepare the approved lower-version image, then explicitly use `powershell.exe -NoProfile -File release.ps1 -Mode Run -AllowExtractorDowngrade` (add `-Auth` for staging). A manual run does not rewrite pins. Reconcile the override before the next build.

## Rollback

Before cutover the launcher reads the actual container image ID and stores it as a unique recovery tag printed in the console or update.log. It also preserves :prev. The candidate is created before the old container stops. The original container is retained under a temporary name until the candidate passes image and health checks, plus anonymous smoke on Deploy when enabled and smoke and lock promotion on Update. Failure removes only the candidate and restores the original container with its existing configuration and volume. A previously running container must pass health and image identity verification. An originally stopped container remains stopped. The launcher returns failure even after successful restoration. First installation has no automatic rollback target.

For interrupted recovery inspect container names, IDs, mounts and the saved recovery tag before proceeding. Restore the retained original container if present. Otherwise tag the recorded recovery image as reelsense-server (or reelsense-server:auth) and use the matching launcher revision and configuration. Older images without preflight.py need their matching launcher. Disable cookie mounts before reverting to a version without credential isolation. Restore the corresponding extractor pins explicitly. For Compose retain and tag the original image independently before deployment, then restore it with `docker compose up -d --no-build --force-recreate reelsense` in the original project. Never delete the data volume. Do not overwrite newer billing records with old backups. Keep recovery tags until verification, then review their disk usage.

## Final staging retest

**Historical qualification example.** Do not replay a first migration, switch branches or run a live cutover on an existing guarded deployment. For a new instance, plan a separate guarded recovery and review [security boundaries](../SECURITY.md#runtime-boundaries).

These examples are for a separately approved staging host. From the actual staging checkout verify the expected revision and absolute file location. Do not print the environment file or unfiltered Docker inspection output.

```powershell
git branch --show-current
git status --short
git rev-parse HEAD
Resolve-Path .\.env.auth
powershell.exe -NoProfile -File .\tests\release-offline.ps1
docker inspect --format '{{.Id}} {{.Image}} {{range .Mounts}}{{.Name}} {{.Destination}} {{end}}' reelsense-server-auth
```

Stop if the branch differs or the checkout has unexpected changes. Select the approved revision separately. Compare HEAD with the approved SHA. Follow the backup and drain procedure above. Set these lines once in the checkout's .env.auth, preserving Entra configuration, keys, limits and storage. A file in the parent directory has no effect.

```dotenv
DEPLOYMENT_ENV=staging
FRAME_DOWNLOAD_MAX_MB=256
DEPLOY_SMOKE=1
```

For this revision use Deploy with **-Auth** to build and test the staging image. The plain deploy.bat targets production. Deploy and Update use an anonymous public fixture without paid providers. Never use a personal jar to make a failed smoke check pass. Network or platform refusal can cause rollback. Setting DEPLOY_SMOKE=0 explicitly skips that check. The Run path skips both build and smoke. For subsequent configuration-only changes use `.\run.bat auth` after confirming the existing :auth tag is the intended image. This replaces the staging container and keeps its named volume. Production can later use DEPLOYMENT_ENV=production in .env under separate approval.

```powershell
powershell.exe -NoProfile -File .\release.ps1 -Mode Deploy -Auth
if ($LASTEXITCODE -ne 0) { throw 'Check rollback before continuing' }
curl.exe -fsS http://127.0.0.1:8011/healthz
docker inspect --format '{{.Image}} {{.State.OOMKilled}} {{range .Mounts}}{{.Name}} {{.Destination}} {{end}}' reelsense-server-auth
docker image inspect --format '{{.Id}}' reelsense-server:auth
docker stats --no-stream reelsense-server-auth
docker exec -u app reelsense-server-auth df -h /scratch
```

- Verify the printed path, staging target, port 8011, checkout and image SHA, Docker limits, concurrency, global and effective frame limits. Compare image IDs and confirm transcribe-mcp-auth-data at /data. Verify public health returns only ok through the tunnel.
- Recheck Entra session continuity, denied caller, 14 tools, help and authenticated health. Check UTC date, uptime increasing, private cache and 256 MiB effective fallback. Recheck metadata, comments, short links and frames including the 14-minute case.
- Use mocked providers on a disposable copy for uncached and repeated requests, visual ranking, provider failure, quota use and partial diarization. Any live provider calls require separate approval. Check matching scores, actual fallback method, JPEG delivery and identical cached segments. Check cross-user denial, cookie absence and expiry.
- Exercise two jobs plus a waiter, cancellation and cleanup. Sample stats and scratch repeatedly during and after load. Account for shared Docker engine capacity. Check concurrent services, OOM events, logs, rotation, deadlines and disk headroom. Repeat failure rehearsals and outbound isolation checks above on a disposable engine. Record actual recovery IDs and OAuth continuity before approving production.

## Recovery tag retention

No automatic deletion. Pause scheduled updates and review each target separately after verification.

```powershell
docker ps -a --no-trunc --format '{{.ID}} {{.Names}}'
docker ps -aq | ForEach-Object { docker inspect --format '{{.Image}}' $_ }
docker image ls --no-trunc --format '{{.Repository}}:{{.Tag}} {{.ID}}'
```

Protect all container image IDs, both current tags, each target's :prev, the last verified working ID, every operator-protected tag and ID, and unresolved incident backups. Keep the newest three **distinct** recovery image IDs per target in addition to protected images. Sort recovery-YYYYMMDDTHHMMSSZ-nonce tags by UTC tag timestamp. Image creation time can predate recovery. Keep undated, tied or ambiguous entries unless deployment records establish order. Only unprotected older recovery tags are eligible for individual manual review. Recheck references immediately before separately authorised removal by exact tag. Never prune, force removal, delete by ID or remove volumes.

## Windows network segmentation

Follow the [staging-first migration and rollback procedure](release-1-networks.md) from the actual launcher checkout. Ordinary Run, Deploy and Update preserve an existing legacy shared installation until explicit migration. Do not run tunnel.bat during migration. A bridge separates peers. Keep the per-container firewall enabled as well.
