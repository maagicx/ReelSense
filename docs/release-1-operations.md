# Release 1 operator checklist

## Outbound policy

Before wider access, exercise an isolated deployment with synthetic content and no real credentials. Inventory yt-dlp and Deno extractor traffic, ffmpeg remote streams, ffprobe and local clip processing, TikTok pages, slides and profile images, card proxy fetches, and separate client-side card image loads. The same server also needs configured OAuth discovery and token endpoints, Deepgram, and enabled AudD, Voyage, Spotify and Apple endpoints. Cloudflared is a separate container.

1. On Linux, isolate the media workload on a dedicated bridge. Apply default-deny outbound rules before starting it. Cover forwarded traffic (DOCKER-USER for Docker's iptables backend or an equivalent forward hook for nftables), host INPUT and the workload namespace OUTPUT for loopback. Preserve established replies, local health checks and DNS only to the designated resolver. Restrict new connections to required public web destinations. Deny both address families for host addresses including public aliases, bridge peers, LAN, VPN, metadata, link-local, reserved and other non-public ranges. Cover translated addresses and proxy routes. Keep private identity services separate from downloader access.
2. On Docker Desktop the Linux network runs inside a VM. Do not assume Windows host port binding or Linux host firewall instructions cover it. Use an isolated Linux worker VM with equivalent rules or an internal-only worker network with a mandatory filtering gateway. Deny direct routes, including host.docker.internal, and enforce destination checks at connection time. Ensure DNS and health checks still work. The repository does not provision this boundary.
3. After recreation test a controlled public download and HTTPS redirect, extractor-selected stream, manifest segment, thumbnail and subprocess fetch against synthetic IPv4 and IPv6 sinks. Include changed DNS answers and host aliases. Require zero internal sink connections, public success, unchanged sign-in and healthy service. Record firewall counters, effective routes and image IDs. Repeat after restart. Mocks cannot certify this.

## Configuration and migration

These are starting values. Confirm CPU, memory and disk headroom on the Linux host or Docker Desktop VM. Use plain unquoted values in Windows environment files.

| Setting | Default | Effect |
|---|---|---|
| RS_CPUS | 4 | CPU ceiling |
| RS_MEMORY | 6g | Total memory including tmpfs use |
| RS_PIDS | 256 | Process and thread ceiling |
| RS_SCRATCH | 2g | Disposable RAM-backed /scratch, separate from /data |
| DOWNLOAD_MAX_MB | 512 | yt-dlp source cap. Existing 50 MB frame fallback and 200 MB converted audio limits remain |
| DOWNLOAD_TIMEOUT_S | 900 | Download progress deadline in seconds |
| JOB_TIMEOUT_S | 1800 | Cooperative processing budget in seconds |
| CONCURRENCY | 2 | Existing worker setting now also limits active media and lookup calls |
| MAX_WAITING | 10 | Total waiting calls |
| MAX_OUTSTANDING_PER_USER | 4 | Active plus waiting per user |
| COOKIE_OWNER_ID | empty | Anonymous by default. Assign one exact provider ID only after confirming the subject |
| CACHE_POLICY | private | Optional public or disabled mode, described in README |
| RS_LOG_SIZE | 10m | Maximum Docker log file size |
| RS_LOG_FILES | 3 | Maximum server log files |

No schema change. Keep existing .env, .env.auth, cookies, provider registration, signing key, project directory and volume names. Add overrides individually. Windows staging uses .env.auth. Container launchers select /scratch for temporary downloads. Do not put persistent paths there. Keep custom cache paths on persistent storage. Normal entrypoint maintenance deletes up to 500 expired rows per table immediately and hourly. Writes also prune. Manual ASGI launches bypass scheduled maintenance. Expiry does not erase backups or SQLite free pages.

Cache keys change once on upgrade. Existing rows age out under existing TTLs and become readable again by older code on rollback. Restrict access throughout migration. Changing a cookie file requires recreation. Disable mounts before rolling back to a version without owner enforcement. New cache misses may consume paid minutes. Switching branches alone leaves the running image and named volumes unchanged.

## Branch test procedure for a later authorised window

1. After approval, create and publish release/1-security-hardening from the reviewed changes. Keep main unchanged until live verification succeeds. Use the same checkout directory and Compose project throughout. Pause scheduled updates during testing. Select the published branch with `git switch release/1-security-hardening`. Confirm `git branch --show-current`, `git status --short` and `git rev-parse HEAD` match the reviewed revision. Avoid printing environment values.
2. Drain active jobs. Record the running container's actual image ID with `docker inspect --format "{{.Image}}" reelsense-server` (Compose uses reelsense). Tag that ID as `reelsense-server:before-release1` or `reelsense:before-release1`. Keep this independent tag because automatic updates replace :prev. Snapshot a stopped copy of the data volume, test restore on a disposable copy and protect the original configuration separately. Never delete volumes.
3. Use Docker Desktop Linux containers or Linux with BuildKit. Run `python -m unittest discover tests` with the project's dependencies. BuildKit runs the tests offline during builds too. For a Windows staging instance first use `build.bat auth` and `run.bat auth` with separate .env.auth, port 8011 and transcribe-mcp-auth-data. Staging uses the same host cookie file if present. Leave its owner empty.
4. On Windows, `build.bat` builds the checked-out tree using extractor.lock. Inspect and scan this image before `run.bat` recreates reelsense-server on port 8010 using transcribe-mcp-data. The optional deploy.bat fast-forwards from the same branch name on origin before building and running. Use separate build and run commands for a specific reviewed revision. run.bat alone uses the existing image. For Compose use `docker compose build reelsense`, scan, then `docker compose up -d --no-build reelsense` with the original project name and tunnel profile as applicable. Keep its original project-prefixed reelsense-data volume. Do not switch launch families.
5. Record image ID, registry digests where available, Python package versions from /app/resolved.txt, ffmpeg and Deno versions. Scan dependencies and images with the operator's scanner, for example `docker scout cves reelsense-server` where configured. Resolve unacceptable findings before promotion. The base tag and apt repositories still move. Keep the actual tested image for exact restoration.
6. Check /healthz, existing OAuth sign-in, allowlist and Entra denial, client discovery, card rendering and compact/full results. Test log rotation, synthetic error markers, queue overflow and recovery, temporary storage exhaustion, restart and child termination. Confirm app UID 10001 can write /scratch, no partial files survive recreation, and usage counters and OAuth registrations persist. Confirm newly scoped cache hits across recreation. Check private accounts with synthetic media, including revocation. Run outbound checks above before wider access. No paid calls are needed for the offline suite.
7. For a separately authorised live extractor test, use `docker exec -u app -e HOME=/home/app reelsense-server sh /app/smoke.sh`. This contacts a real platform. update.bat builds a fresh extractor candidate from the checked-out tree, captures the image ID and package list in update.log, restarts, checks health and runs this smoke test. It automatically retags :prev and restarts on failure. It is a deployment command. Rehearse a failing candidate on an isolated Docker engine before enabling scheduling. Keep scheduled updates paused if scanning must occur before every promotion.
8. To stage a fresh extractor without replacing the running image, build `docker build --build-arg YTDLP_BUILD=refresh-1 -t reelsense-server:candidate .` with a new token each time. Inspect `docker run --rm --network none --entrypoint cat reelsense-server:candidate /app/resolved.txt`. After testing, record the extractor-specific versions in extractor.lock, preserving the default and curl-cffi extras. Rebuild normally and repeat verification. An automatic refresh alone does not edit the lock. Merge only after the reviewed revision passes live verification.

## Rollback

Stop new requests. Keep the same environment, signing key and persistent volume. For Windows run `docker tag reelsense-server:before-release1 reelsense-server` and then `run.bat`. For Compose use `docker tag reelsense:before-release1 reelsense` and `docker compose up -d --no-build --force-recreate reelsense` in the same project. Use the matching saved launcher revision if older images need different resource settings. Verify health, smoke, sign-in and counters again. Do not run a build or deploy script until the correct source branch is selected. Restoring older database files over newer billing records could lose usage. No data restore is expected for this release.
