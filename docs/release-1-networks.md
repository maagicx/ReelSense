# Windows Docker Desktop network migration

Use the Windows launcher checkout on AI-Agent. Run each phase only after its own approval. No Cloudflare dashboard edits, tunnel recreation, live application network disconnects or unrelated service changes are needed. Allow a brief interruption to the selected application. Adding a network to the running shared connector changes its routing table, so check all existing routes after each phase.

| Bridge | After staging | After later production approval |
| --- | --- | --- |
| reelsense | tunnel, production, existing unrelated services | tunnel and existing unrelated services |
| reelsense-staging | tunnel and reelsense-server-auth | unchanged |
| reelsense-prod | no change | tunnel and reelsense-server |

Keep the service origins `http://reelsense-server:8010` and `http://reelsense-server-auth:8010`. Port 8011 is the staging loopback host port only. The shared connector is `reelsense-tunnel`.

## Before each phase

1. Use the actual local checkout with the target environment file, cookie file if used and approved extractor pins. Confirm Docker context and that Docker Desktop uses Linux containers. Confirm the existing shared network has normal gateway priority 0. The Docker CLI and engine must support gateway priority. Stop on errors or unexpected state. Do not upgrade Docker Desktop during migration.
2. Pause competing deployments and scheduled refreshes, drain jobs on the selected target and verify the configuration and recoverable data backup. Migration reuses the **actual running image ID**, re-reads the target's environment, cookies and launch limits, and reuses its named /data volume. Reconcile configuration drift first. It requires a running Windows-managed application with preflight.py and the existing running tunnel.
3. Check the branch before pulling. Compare HEAD to the approved revision. Do not switch to older launchers after migration. They hard-code the shared network.

```powershell
if ((git branch --show-current) -ne 'release/1-security-hardening') { throw 'Wrong branch' }
git status --short
git pull --ff-only origin release/1-security-hardening
if ($LASTEXITCODE) { throw 'Pull failed' }
git rev-parse HEAD
Resolve-Path .\.env.auth
docker context show
docker info --format '{{.OSType}}'
docker network connect --help | Select-String 'gw-priority'
powershell.exe -NoProfile -File .\tests\release-offline.ps1
if ($LASTEXITCODE) { throw 'Offline harness failed' }
```

Record the following safe inventory before and after each phase in the same PowerShell session. Verify existing networks, gateway settings, image IDs, tunnel ID, unrelated service IDs and volumes. Do not export raw container inspection data.

```powershell
function Show-ReelSenseNetworks {
    $names = @('reelsense-tunnel','reelsense-server','reelsense-server-auth')
    $names += @(docker network inspect --format '{{range .Containers}}{{println .Name}}{{end}}' reelsense)
    if ($LASTEXITCODE) { throw 'Cannot inspect shared network' }
    foreach ($name in ($names | Where-Object { $_ } | Sort-Object -Unique)) {
        docker container inspect --format '{{.Name}} {{.Id}} {{.Image}} {{.State.Running}} {{range $n,$v := .NetworkSettings.Networks}}{{$n}}={{$v.GwPriority}} {{end}}{{range .Mounts}}{{.Name}} {{.Destination}} {{end}}' $name
        if ($LASTEXITCODE) { throw "Inspect failed for $name" }
    }
}
Show-ReelSenseNetworks
$StagingOrigin = (Read-Host 'Public staging HTTPS origin').TrimEnd('/')
```

## Staging first

No file edit is required for the defaults. To pin an explicit target, set `REELSENSE_NETWORK=reelsense-staging` once in the checkout's .env.auth only. Do not edit .env during staging. An explicit selection on a legacy shared installation blocks ordinary cutover until migration. Custom names can append a hyphen and 1 to 32 lowercase letters, digits, underscores or hyphens, beginning with a letter or digit. Keep a custom setting across releases. The opposite environment, shared network and built-in networks are invalid settings.

```powershell
powershell.exe -NoProfile -NonInteractive -File .\release.ps1 -Mode Migrate -Auth
if ($LASTEXITCODE) { throw 'Check staging and rollback status before proceeding' }
Show-ReelSenseNetworks
docker network inspect --format '{{range .Containers}}{{println .Name}}{{end}}' reelsense-staging
docker network inspect --format '{{range .Containers}}{{println .Name}}{{end}}' reelsense
curl.exe --noproxy '*' -fsS http://127.0.0.1:8011/healthz
curl.exe -fsS "$StagingOrigin/healthz"
```

Expect only the staging application and tunnel on reelsense-staging, and no staging application on reelsense. The staging application must have exactly one network. Confirm transcribe-mcp-auth-data, the same application image and a healthy Entra session. The tunnel ID, production application ID and all unrelated IDs must be unchanged. Verify the other published routes through their usual authorised clients.

Rerunning Migrate checks the selected network, restores a missing tunnel attachment, and checks local and origin health without replacing an already migrated application. Run it again after a successful cutover to verify this. The route check uses a short-lived, unprivileged read-only Python container from the same image in the tunnel's network namespace with no mounts or environment file. It requests only the target's /healthz by Docker DNS. External Cloudflare ingress and OAuth still need independent verification.

After a separately approved normal staging deployment, repeat the inventory. Run, Deploy and Update share the same network selection. An existing dedicated application keeps its configured bridge. A missing default setting still selects the dedicated default on migrated or fresh installations. A missing custom setting, unexpected additional bridge, active unrelated peer, incompatible driver or missing required tunnel attachment stops normal cutover. Legacy applications still on reelsense without a selection retain it with a warning. No regular launcher connects an isolated application to reelsense.

## Production only after separate approval

Repeat the preflight and inventory. Confirm successful staging, preserved staging attachment and the intended production checkout. Optionally pin `REELSENSE_NETWORK=reelsense-prod` in that checkout's .env during this approved window. No staging file changes are needed.

```powershell
Resolve-Path .\.env
powershell.exe -NoProfile -NonInteractive -File .\release.ps1 -Mode Migrate -Production
if ($LASTEXITCODE) { throw 'Check production and rollback status before proceeding' }
Show-ReelSenseNetworks
docker network inspect --format '{{range .Containers}}{{println .Name}}{{end}}' reelsense-prod
docker network inspect --format '{{range .Containers}}{{println .Name}}{{end}}' reelsense-staging
docker network inspect --format '{{range .Containers}}{{println .Name}}{{end}}' reelsense
curl.exe --noproxy '*' -fsS http://127.0.0.1:8010/healthz
$ProductionOrigin = (Read-Host 'Public production HTTPS origin').TrimEnd('/')
curl.exe -fsS "$ProductionOrigin/healthz"
curl.exe -fsS "$StagingOrigin/healthz"
```

Expect the final table above, the same production image, transcribe-mcp-data, OAuth continuity and normal unrelated routes. Verify persistence again after the next approved application update and Docker Desktop restart.

## Rollback

Before retiring the original container the launcher verifies image, health, exclusive application membership, tunnel attachment and the migration origin route. A cutover failure attempts to restore and verify the original container, image, network and volume. Examine the exit status and confirmation. If restoration fails, stop and follow [interrupted recovery](release-1-operations.md#rollback). A newly created bridge and additional tunnel attachment are safe to retain for retry. No script disconnects the tunnel or deletes a network.

For an approved reversal after successful migration, select **one** command. This deliberately restores shared reachability for that target. It reuses the current running image and target volume. Repeat the inventory and relevant health tests above. Rerunning the same reversal verifies the already shared application. With a pinned dedicated setting, normal launches stay blocked until re-migration or explicit removal of that setting during an approved legacy rollback.

Staging reversal only

```powershell
powershell.exe -NoProfile -NonInteractive -File .\release.ps1 -Mode RestoreShared -Auth
if ($LASTEXITCODE) { throw 'Verify staging recovery' }
```

Production reversal only after separate approval

```powershell
powershell.exe -NoProfile -NonInteractive -File .\release.ps1 -Mode RestoreShared -Production
if ($LASTEXITCODE) { throw 'Verify production recovery' }
```

## Tunnel lifecycle and Compose

Do not run tunnel.bat for migration. For a future separately approved connector replacement it reads the existing token from .env, keeps the shared bridge, snapshots all existing connector memberships and includes the actual application bridges. With no application present it can use an explicitly configured target. The existing connector must still exist to discover any additional unrelated networks. Keep a separate inventory for disaster recovery. The replacement starts alongside its predecessor, verifies memberships and waits for registration before taking the name. A failure before handoff retains the original connector. Registration cannot prove every route. Verify all published applications and the dashboard. For nonstandard aliases, fixed IPs, custom routes or other custom connector arguments, review and preserve them manually before replacing. This helper is scoped to the standard token-based Windows connector.

For a fresh Windows installation start the applications before creating the connector. If adding a new application behind an already running connector, first provision the empty dedicated user-defined bridge and attach the connector with gateway priority -1 under separate approval. Verify membership before first launch. Normal launches never automatically alter an existing connector.

The standalone Compose project already isolates its service and optional connector on a project-scoped default network with its own volume. Its service DNS name is reelsense. Preserve that project and volume. Do not enable its tunnel profile alongside the Windows tunnel or use Compose to manage these Windows containers.

See [SEC-01 outbound recommendations](release-1-egress.md) for the remaining boundary.
