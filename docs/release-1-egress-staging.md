# SEC-01 staging change proposal

**Review only for live changes.** The [disposable integrated lab](release-1-integrated-lab.md) is authorised and supersedes the manual gate 1 smoke test for AI-Agent. No live change is approved. The AI-Agent capability pilot passed. The operator confirmed [integrated v2 acceptance](release-1-integrated-lab.md#v2-acceptance). Publishing code, changing configuration and deploying to staging require separate approval. Production is out of scope.

## What changes

On each container start the root entrypoint loads a single atomic nftables transaction into its own network namespace. A conflicting table, invalid extra network, insufficient permission or unavailable kernel support stops startup. The installer never flushes any table. It relinquishes NET_ADMIN before the data and cookie setup. An unprivileged tini then runs the app as UID 10001. Startup checks PID 1 and the child for empty capability sets and no-new-privileges. A UDP send to a prohibited loopback port must return a permission error. This is a startup check, not a complete policy audit.

The launcher and Compose drop default capabilities and grant only NET_ADMIN for installation, SETPCAP, SETUID and SETGID for the drop, and CHOWN, DAC_OVERRIDE and FOWNER for existing volume and cookie permissions. Do not use host or shared network namespaces, Docker init, a privileged container or an overridden application entrypoint. Docker administrators and fresh root exec commands remain trusted. Use docker exec -u app for diagnostics. The Compose health command drops to UID 65534, the only health exception for TCP 127.0.0.1:8010. The normal app cannot open new loopback connections there.

Allowed paths are established replies, embedded Docker DNS on 127.0.0.11 UDP/TCP 53, IPv6 neighbour discovery with hop limit 255, the health exception and public TCP 80/443 outside exclusions. Special address ranges and other outbound protocols are denied. No cgroup path is involved. No API, queue, OAuth, cache, cookie policy or resource defaults changed.

Review AI-Agent's VPN, local public routes, custom translation prefixes and sensitive public endpoints. Add any required network exclusions as a comma-separated list in REELSENSE_DENY_CIDRS in the actual checkout's .env.auth. Use canonical CIDRs without quotes. Omission adds no extra exclusions. Invalid entries refuse startup. No configuration disables the guard. Address filtering cannot identify tenants behind shared public proxies, block arbitrary DNS tunnelling or guarantee protection against exfiltration over allowed public HTTPS. Retain independent origin authentication. If these limitations are unacceptable, pause for gateway or VM review.

## Gate 1 — disposable integrated image accepted

The AI-Agent v2 exercise passed. Preserve the tested source. Review any different build inputs before deployment, especially an ignored extractor.approved.lock, which takes precedence during a normal build and was absent from v2. No additional route exclusions are currently indicated. The lab used an empty Git build argument. Expect the reviewed Git SHA on the staging image and a new image ID and build time. Registry and OS package resolution can change. Record and compare the resolved manifest and image identity.

The legacy diagnostics-v3 scripts target the earlier image. Do not rerun them for this gate. Compose remains a separate installation requiring independent acceptance. Never start Compose on AI-Agent.

## Gate 2 — first staging cutover, pending approval

1. Require successful gate 1, a reviewed published SHA and specific approval for the staging window, the backup interruption and the legacy rollback exception. Use the actual staging checkout, with the approved revision already checked out. Never run deploy.bat or update.bat for staging. Stop on drift.
2. Pause scheduled updates and new staging requests. Confirm zero active and waiting jobs. Record the current checkout, actual container and image IDs, network, :auth tag and approved pins. Securely back up .env.auth including Entra secrets and signing material, cookies.auth.txt if present and extractor.approved.lock if present. During the approved window stop only the staging container for a consistent full backup of transcribe-mcp-auth-data including OAuth, SQLite and cache files. Verify the backup checksum and a restore to a disposable volume. Restart the same legacy container and confirm health before starting the transaction so automatic rollback restores a running service. Keep backups encrypted outside the checkout. Never stop the shared tunnel. Retain the original extractor pins and record the recovery tag. Confirm expected staging-only cookies, Entra settings, DEPLOYMENT_ENV=staging, FRAME_DOWNLOAD_MAX_MB=256, DEPLOY_SMOKE=1 and the existing reelsense-staging bridge. The tunnel must already belong to it. Record service identities, routes and monitoring before the window. Do not reconnect any network.
3. Review only the following command sequence. Replace the placeholder with the reviewed SHA. The first activation may restore the **previous unfiltered container** if cutover fails. Without explicit acceptance of this risk the launcher refuses replacement. The switch never permits running an unguarded candidate. If legacy recovery is unacceptable, postpone the cutover.

```powershell
$approved = '<approved 40-character SHA>'
if ((git branch --show-current) -cne 'release/1-security-hardening' -or (git rev-parse HEAD) -cne $approved -or (git status --porcelain)) { throw 'Checkout mismatch' }
Resolve-Path .\.env.auth
docker.exe inspect --format '{{.Id}} {{.Image}} {{range .Mounts}}{{.Name}} {{.Destination}} {{end}}' reelsense-server-auth
docker.exe network inspect --format '{{range .Containers}}{{.Name}} {{end}}' reelsense-staging
powershell.exe -NoProfile -NonInteractive -File .\tests\release-offline.ps1
if ($LASTEXITCODE) { throw 'Launcher tests failed' }
```

Check that the local Docker context is desktop-linux, the remote and branch are correct and the working tree is clean before updating. After publication and approval fetch just the release branch and fast-forward only to the approved SHA. Do not follow a newer remote tip automatically. Record the backup before cutover. If extractor.approved.lock exists, stop and compare it to the tested lock without deleting or overwriting it.

Only after confirming the correct host, local Docker context, paths, volume transcribe-mcp-auth-data, image, service state and tunnel membership manually, the first activation command would be

```powershell
powershell.exe -NoProfile -NonInteractive -File .\release.ps1 -Mode Deploy -Auth -AllowLegacyRollback
if ($LASTEXITCODE) { throw 'Stop and verify recovery' }
```

Subsequent guarded Deploy operations omit -AllowLegacyRollback. Configuration-only Run uses run.bat auth with the verified guarded image. Both use a disposable network-none entrypoint probe before replacement. Keep the existing loopback 8011 mapping and internal port 8010.

## Gate 3 — acceptance and rollback

```powershell
docker.exe exec -u app reelsense-server-auth python -I -S /app/egress_guard.py check
if ($LASTEXITCODE) { throw 'Guard verification failed' }
curl.exe --noproxy '*' -fsS http://127.0.0.1:8011/healthz
if ($LASTEXITCODE) { throw 'Local health failed' }
# Set this session-only value to the verified staging HTTPS origin before testing.
if ($env:STAGING_ORIGIN -notmatch '^https://[a-zA-Z0-9.-]+$') { throw 'Check staging origin' }
curl.exe -fsS "$env:STAGING_ORIGIN/healthz"
if ($LASTEXITCODE) { throw 'External health failed' }
curl.exe -sS -D - -o NUL -X POST "$env:STAGING_ORIGIN/mcp" | Select-String '^(HTTP/|WWW-Authenticate:)'
docker.exe exec -u app reelsense-server-auth cat /app/build-info.json
docker.exe image inspect --format '{{.Id}}' reelsense-server:auth
docker.exe inspect --format '{{.Image}} {{.State.Status}} {{.RestartCount}} {{range .Mounts}}{{.Name}} {{.Destination}} {{end}}' reelsense-server-auth
docker.exe network inspect --format '{{range .Containers}}{{.Name}} {{end}}' reelsense-staging
```

Require guard proof reelsense-egress-v1, health ok, anonymous MCP 401 with Bearer challenge, existing Entra session, correct authenticated build and limits, all 14 tools, cache retention, media extraction and permitted provider access. Verify unchanged production, connector, n8n, Quantix and WhatsApp identities, networks and normal monitoring. Do not target live neighbours with denial probes.

Preflight failure must leave the existing service running. During cutover the original remains available until image, health, runtime proof, membership and smoke succeed. Automatic recovery restarts that exact original, verifies its image, membership, health and guarded proof when applicable, restores the tag and returns failure. Check the recorded ID and any legacy warning. Treat a failed recovery check as an incident. Never skip the guard or delete volumes. The switch is per invocation, with no persisted one-use lock. Never append it to a scheduled command or reuse it on a retry without reviewing the predecessor again. A restored legacy process has no SEC-01 network enforcement. Restrict staging access, document the exposure, stop the rollout and require a new decision. After a successful cutover the original container is gone. Any later manual rollback requires separate approval, matching launcher and configuration, and the recorded recovery image. A legacy image needs its prior launcher and an explicit decision to reopen the gap. See [rollback](release-1-operations.md#rollback).
