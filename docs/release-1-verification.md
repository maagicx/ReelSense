# Release 1 staging evidence

## Diagnostics-v3 acceptance on AI-Agent

Both disposable Docker Desktop exercises **passed** on Windows 11, cgroup v1 with cgroupfs. Evidence is the operator's report. No rerun needed. See the [subsequent integrated v2 acceptance](release-1-integrated-lab.md#v2-acceptance).

| Gate | Observed result |
| --- | --- |
| Workload | Exit 0. All 12 admitted jobs completed with two active and ten waiting. Overflow rejected. Cache reuse, private scope, deadline and client disconnect recovery passed. Cleanup succeeded. |
| Resource limits | Peak memory 1,676,361,728 bytes (1,598.7 MiB of 6 GiB). Peak scratch 1,493,172,224 bytes (1,424 MiB of 2 GiB), leaving 624 MiB at that point. Zero memory limit hits, OOM kills, PID limit events and restarts. PID peak unavailable. |
| Rollback | Exit 0. Preflight rejection, automatic rollback after HTTP 503, automatic rollback after injected smoke failure and successful replacement passed. Both injected failures restored the original container and image. Identity, network membership, persistent transcript and HTTP health verified in all four scenarios. Cleanup succeeded. |

Retain concurrency two and current resource limits. RAM-backed scratch contributes to memory use. Do not add the peaks. Synthetic media and provider fixtures establish behaviour for this exercise only. Real fragmentation, provider buffering, peak tasks and hard termination of hung descendants remain unquantified. The rehearsal did not exercise live OAuth or prove outbound enforcement.

## Resumed 19 December 2026

The local branch still matches the accepted 05bada5 deployment. No repeat deployment is required. Full-video cache retention and the idle baseline are accepted. The operator reported 2 of 2 unexpired segment sets inferred to predate deployment at a confirmed historical TTL of 604800 s, plus an authenticated full cache hit without a provider call. The idle measurements are recorded in the [baseline](release-1-baseline.md#full-video-retention-and-idle-baseline-accepted--19-december-2026). No need to repeat these probes. The new Windows helper combines both checks. Its offline harness passed with mocked Docker commands, including wrong volume and TTL rejection. There has been no direct access to AI-Agent.

Use the standalone ReelSense-StagingEvidence.ps1 supplied to the operator or copy tests/staging-evidence.ps1 and tests/retention_probe.py together. In the second case substitute staging-evidence.ps1 in the command below. Check authenticated staging health for zero active and waiting jobs immediately before sampling. Run on AI-Agent from the folder containing the script.

```powershell
powershell.exe -NoProfile -NonInteractive -File .\ReelSense-StagingEvidence.ps1
```

Append `-HistoricalTtlSeconds 604800` only if the historical seven-day TTL is confirmed. The current value alone cannot establish that history. The helper validates the staging image revision, cache path and volume, runs the read-only inspection with networking disabled, and reads the available container resource counters. Confirm the reported creation timestamp matches the accepted deployment. Record the aggregate result and counters only. The detailed and optional reference checks below remain available if necessary.

## Isolated Linux results

Local Docker Desktop was unavailable. On a separate Linux workstation, from the repository root run `bash tests/isolated-workload.sh` with a disposable test environment, .venv, FFmpeg, systemd user service access, delegated cgroup v2 controllers and user namespace support. Do not run this load on the shared staging/production engine. The script creates temporary services with a four-core CPU quota, 6 GiB memory, no swap, 256 tasks, private network and mount namespaces, and a private 2 GiB tmpfs except for the explicit exhaustion case. Check the wrapper's per-service memory.peak and pids.peak counters. The inner Python probe expects a container cgroup root and can report null under systemd.

| Workers | Source per worker | Extra per worker | Scratch MiB | Peak memory MiB | Peak tasks |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 64 | 0 | 64.14 | 129.96 | 71 |
| 2 | 64 | 0 | 128.16 | 218.10 | 139 |
| 1 | 256 | 0 | 256.14 | 321.96 | 71 |
| 2 | 256 | 0 | 512.16 | 602.61 | 129 |
| 1 | 512 | 0 | 512.14 | 579.16 | 71 |
| 2 | 512 | 0 | 1024.16 | 1114.54 | 122 |
| 2 | 512 | 200 | 1424.16 | 1470.71 | 139 |

Sizes are MiB. The final row covers ten sequential invocations in one service with a fresh Python process per invocation. Each returned the filesystem to zero allocated bytes. The separate 96 MiB mount exhausted during two 64 MiB writes and recovered for a two-worker 1 MiB run (137.60 MiB service peak and 137 tasks). All eight services had zero OOM events, OOM kills and task-limit hits. This is synthetic padding with genuine short FFmpeg work. It cannot measure sustained server memory growth. Active cancellation was tested separately with two blocked worker threads, cancellation of both awaiting tasks, a queued replacement and cleanup.

Earlier plan, now superseded by the diagnostics-v3 results above. Capture Docker-specific health, memory events, mounted storage, slow-client cancellation and worker deadlines. Keep the current limits. Do not repeat migration, exercise production or start Release 2.

## Next-session handover


Historical handover from 18 December 2026. The current status is recorded above. Resume from the local workspace on `release/1-security-hardening`. The published branch and operator-confirmed staging deployment are at `05bada55ccbf424eb263afb6ba732df09c9f8d63`. The verification scripts below are local additions. They are absent from that published revision. Keep local changes intact. No new deployment is needed for the next checks.

### Accepted evidence

- Earlier staging checks covered Entra, 14 MCP tools, help, YouTube metadata, channel, listing, search and comments, short TikTok links, frames, automatic language detection, Nova-3 and visual JPEG delivery. The 14-minute TikTok succeeded at 256 MiB. Exact slide ranking remains deferred. The original 15.60 s and 4.20 s transcript calls had identical segments and timestamps. Both took hourly slots.
- The operator confirmed staging segmentation and gateway priorities, public health, authenticated MCP, HTTP 401 with a Bearer challenge for unauthenticated MCP, working public outbound access and cached and fresh transcription **before** normal redeployment.
- Steps A–D passed. Repeating migration was idempotent. Normal staging deployment passed 168 tests and extractor smoke. Isolation, gateway priorities, the staging volume, OAuth session, authenticated health and both health endpoints survived. Production, tunnel and unrelated container IDs stayed unchanged. Do not repeat migration or deployment for this gate.
- Local checks passed 172 Python tests normally and 172 with socket restrictions, separate MCP contracts, the mocked Windows PowerShell 5.1 deployment harness and whitespace checks. The 172-test revision is local. Seven synthetic Linux runs passed queue saturation, rejection, cancellation, cleanup and recovery. Two workers with ten waiters reached 1,424.16 MiB of overlapping files with maximum padding. Injected ENOSPC recovery passed. See [the measurements](release-1-baseline.md#concurrent-workload-evidence). Desktop memory and scratch peaks were subsequently measured. Real ENOSPC was exercised on isolated Linux.

### Original sequence

1. In the local workspace check the branch, HEAD and pending files with `git status -sb` and `git rev-parse HEAD`. Preserve the uncommitted acceptance documents and three verification scripts. No pull, reset, rebuild or redeployment is required. AI-Agent commands are for the operator only.
2. **First priority — cached transcript retention.** Before more entries expire, follow [the read-only procedure](#read-only-transcript-retention) below. Confirm the current container creation time corresponds to the deployment under review, the staging volume is transcribe-mcp-auth-data and the cache path is the default. Transfer only the local probe to the operator if needed. Use the historical TTL only if confirmed. Record aggregate counts and the evidence type. Compare a saved pre-deployment segment array only if already available. Never submit a video, call a provider, print private cache data or relax read-only access to obtain evidence. Zero rows or uncertain TTL cannot prove loss. Leave retention open if inconclusive.
3. Collect the staging-only idle resource baseline below. Record authenticated health workload counts, effective limits, scratch use, memory and PID peaks, memory events, OOM status and restart count. Record unavailable counters as unknown. These readings alone cannot establish load headroom.
4. On separately authorised **isolated test capacity**, follow [the disposable workload procedure](#disposable-workload-check). Do not stress the shared AI-Agent engine. Measure cgroup peaks, real ENOSPC recovery, scratch reclamation and subsequent admission. Continue the [runtime checks](release-1-operations.md#memory-budget-and-load-test) for application health, disconnected clients, late workers and subprocess cleanup. Keep existing limits pending evidence.
5. Rehearse failed preflight, health and extractor smoke rollback on a disposable engine. Verify original image, network, volume, session and extractor pins. Review remaining cross-user cache and cookie isolation, TTL expiry, log rotation and client handling checks against the [acceptance matrix](release-1-baseline.md). Record only observed results.
6. Review [SEC-01 outbound options](release-1-egress.md). Successful internet access does not demonstrate denial of private destinations. Keep enforcement and persistence after a future authorised Docker Desktop restart open. Prepare a readiness decision after the outstanding evidence is reviewed.

Production remains on the shared bridge. Staging alone uses reelsense-staging. Keep the shared tunnel running. No production change, connector replacement, Docker Desktop restart, merge, publication of pending work or Release 2 implementation is authorised by this handover.

### Staging-only idle baseline

After resuming, use the staging operator's PowerShell session. Confirm no active or waiting jobs using authenticated health. Record the time and the following output without dumping environment variables.

```powershell
$Stage = 'reelsense-server-auth'
docker inspect --format 'Memory={{.HostConfig.Memory}} NanoCPUs={{.HostConfig.NanoCpus}} PidsLimit={{.HostConfig.PidsLimit}}' $Stage
docker stats --no-stream $Stage
docker exec $Stage df -h /scratch
docker exec $Stage sh -c 'for f in memory.current memory.peak memory.max memory.events pids.current pids.peak pids.max; do if [ -r /sys/fs/cgroup/$f ]; then echo "$f"; cat /sys/fs/cgroup/$f; fi; done'
docker inspect --format 'OOMKilled={{.State.OOMKilled}} RestartCount={{.RestartCount}}' $Stage
```

Compare against the intended 4 CPUs, 6 GiB memory, 256 PIDs, 2 GiB scratch, two active jobs, ten waiting and four outstanding per caller. Source, frame fallback and converted audio limits are 512, 256 and 200 MiB respectively. AI-Agent's 8 CPUs and 15.09 GB are shared engine capacity. Investigate discrepancies before any load work.

These checks use the two standalone Python files under tests in this workspace. Copy them to the operator checkout if it still has only revision 05bada5. Run from the repository root in Windows PowerShell. No rebuild, host restart, connector change, production inspection or provider call is required.

## Read-only transcript retention

Do not submit a URL to transcribe_video or find_on_screen for this check. Either can take an hourly slot and make a paid call on a cache miss. get_transcript polls an in-memory job and cannot verify SQLite retention after replacement.

Confirm the original deployment used /data/transcript_cache.sqlite. Stop if the staging volume or cache path differs. The command reads only the existing named staging volume. The helper runs with a read-only filesystem, no network, no environment file, no app entrypoint and no credentials supplied. The volume contains sensitive state. Use the trusted local staging image only. SQLite mode=ro and query_only prevent normal writes. The probe does no application initialisation or pruning.

```powershell
$Stage = 'reelsense-server-auth'
$Image = docker container inspect --format '{{.Image}}' $Stage
$Created = docker container inspect --format '{{.Created}}' $Stage
$Mounts = docker container inspect --format '{{json .Mounts}}' $Stage | ConvertFrom-Json
$Data = @($Mounts | Where-Object { $_.Destination -eq '/data' })
if ($LASTEXITCODE -or $Image -notmatch '^sha256:[0-9a-f]{64}$' -or !$Created -or
    $Data.Count -ne 1 -or $Data[0].Type -ne 'volume' -or
    $Data[0].Name -cne 'transcribe-mcp-auth-data') { throw 'Unexpected staging target' }
$ReadOnly = @('run','--rm','-i','--pull=never','--network','none','--read-only',
    '--user','10001','--cap-drop','ALL','--security-opt','no-new-privileges',
    '--mount','type=volume,src=transcribe-mcp-auth-data,dst=/data,readonly,volume-nocopy',
    '--entrypoint','python')
$Probe = Get-Content -Raw -ErrorAction Stop .\tests\retention_probe.py
$Probe | docker @ReadOnly $Image -I -B - $Created --ttl 604800
if ($LASTEXITCODE) { throw 'Retention inconclusive. Do not retry through MCP.' }
```

Use --ttl 604800 only if the seven-day write TTL is confirmed for all relevant rows. Omit the flag when uncertain. The cutoff is the current container's creation time. Confirm this is the deployment being checked. The old container can still write between candidate creation and cutover, making this cutoff conservative.

- **unexpired_segment_sets** counts unexpired rows with nonempty timestamped segment arrays across all cache scopes.
- **inferred_predeployment** counts rows for which expiry minus the confirmed historical TTL precedes container creation. Null means no historical TTL was supplied. A positive count supports persistence of some rows, subject to stable clocks and TTL. The schema lacks a creation timestamp.
- **exact_segments_present** is null unless a reference is supplied. For stronger evidence use an already saved pre-deployment JSON response with a top-level nonempty segments array. Keep it outside the checkout. Do not fetch a new response. The optional command compares the entire array, including timestamps and speaker labels, without displaying it.

```powershell
$Reference = (Resolve-Path -LiteralPath (Read-Host 'Existing private response JSON file') -ErrorAction Stop).Path
$ReferenceMount = "type=bind,src=$Reference,dst=/reference.json,readonly"
$Probe | docker @ReadOnly --mount $ReferenceMount $Image -I -B - $Created --reference /reference.json
if ($LASTEXITCODE) { throw 'Reference comparison inconclusive' }
```

A match establishes content presence. Identical content could also have been rewritten. These checks cannot establish a future cache hit for a specific caller, access context or model. Zero, expired rows, invalid JSON, a locked database or missing evidence are inconclusive about historical data loss. Never relax the read-only mount or trigger a provider retry to resolve uncertainty.

## Disposable workload check

Run on **isolated test capacity**, away from production. The shared AI-Agent engine has finite resources. A separate container on that engine still competes with production. Use an approved disposable Linux Docker Desktop engine with the verified staging image already available. Transfer only the trusted image, never the data volume. Set $Image to its verified local image ID. Do not supply live files, credentials, volumes or ports. The following commands use the planned limits and one fresh cgroup per test. Stop if the engine is shared with production or these limits do not match the test plan.

```powershell
$Image = Read-Host 'Verified local image ID including sha256 prefix'
if ($Image -notmatch '^sha256:[0-9a-f]{64}$') { throw 'Expected a local image ID' }
$Work = Get-Content -Raw -ErrorAction Stop .\tests\release_workload.py
function Invoke-ReelSenseWorkload([int]$Jobs, [int]$MiB, [switch]$OutputPadding, [switch]$Full) {
    $Size = if ($Full) { '96m' } else { '2g' }
    $Options = @('run','--rm','-i','--pull=never','--network','none','--read-only',
        '--user','10001','--cap-drop','ALL','--security-opt','no-new-privileges',
        '--cpus','4','--memory','6g','--pids-limit','256',
        '--tmpfs',"/scratch:rw,noexec,nosuid,nodev,size=$Size,uid=10001,gid=10001,mode=0700",
        '-e','TMPDIR=/scratch','-e','TMP_DIR=/scratch','--workdir','/app',
        '--entrypoint','python',$Image,'-B','-',"$Jobs","$MiB")
    if ($OutputPadding) { $Options += @('--output','200') }
    if ($Full) { $Options += '--expect-full' }
    $Work | docker @Options
    if ($LASTEXITCODE) { throw 'Stop and investigate the failed exercise' }
}
foreach ($MiB in 64,256,512) {
    Invoke-ReelSenseWorkload 1 $MiB
    Invoke-ReelSenseWorkload 2 $MiB
}
Invoke-ReelSenseWorkload 2 512 -OutputPadding
Invoke-ReelSenseWorkload 2 64 -Full
```

Require overflow rejection, one waiting cancellation, cleanup and recovery on every run. Only the last constrained run should report enospc=true. Check cgroup peak memory and process counts against limits. Null means unavailable. Process RSS and the largest child RSS are separate measures and cannot be added to infer total memory. scratch_mib is allocated space at simultaneous file overlap, not an aggregate memory peak. Inputs and extra output are padding, with separate short FFmpeg work. The harness does not start MCP or contact a provider. Continue [full runtime load checks](release-1-operations.md#memory-budget-and-load-test) separately, including server health and cancellation during active work.

## AI-Agent Desktop rehearsal

The two standalone transfer files are in the operator's local C:\ReelSense-test folder. Copy both to a writable folder on AI-Agent. No Python installation, source tree, real credentials, application environment files or rebuilding is required. The scripts require PowerShell 5.1 and Docker Desktop Linux containers in the desktop-linux context using the local named pipe, cgroup v1, v2 or hybrid mounts and the staged application image at 05bada55ccbf424eb263afb6ba732df09c9f8d63. Do not run competing releases or both scripts together. Wait for a quiet period. The scripts refuse below 4 GiB available in the VM. This gate cannot reserve capacity or guarantee zero contention on shared hardware.

From that folder run the following sequentially, stopping if either exits unsuccessfully.

```powershell
powershell.exe -NoProfile -NonInteractive -File .\ReelSense-Workload.ps1
if ($LASTEXITCODE) { throw 'Review workload report before rollback' }
powershell.exe -NoProfile -NonInteractive -File .\ReelSense-Rollback.ps1
if ($LASTEXITCODE) { throw 'Review rollback report' }
```

Both scripts inspect only the staging container's image ID and verify its build metadata. They create separate randomly named internal networks and volumes. Only container loopback is used for the application and provider (18341/18342 for workload, 18351/18352 for rollback). There are no published ports. Resources use a unique reelsense.lab label. Container concurrency stays at two, with four CPUs, 6 GiB memory, 256 tasks and 2 GiB scratch. No existing volume or cookie mount is used. Only the stopped, never-started disposable seed containers are snapshotted for the rollback images. No staging or production tag is changed. Cleanup targets the run's containers, tags, network and volume. If interrupted, inspect only the specific logged label before considering any manual cleanup. Never prune.

The workload uses real HTTP MCP calls with synthetic claims and dependencies. Expect simultaneous allocations of 128, 512 and 1,424 MiB under increasing pressure. These are synthetic padded bytes with short FFmpeg operations. Verify counts, queue pressure, health, cleanup, disconnect recovery, cache isolation and cgroup metrics. Missing peak counters are unknown. The deadline check injects an expired budget. Neither external OAuth nor real provider performance is tested.

The rollback script reuses the release launcher's core cutover and recovery statements with lab-only image preparation, private HTTP checks and deterministic smoke injection. Expect preflight rejection without a restart, two deliberate cutover failures (HTTP 503, then smoke), original container and image restoration, and finally a successful replacement. All cases must preserve the private test volume and synthetic transcript. The extractor smoke fault tests the rollback path without contacting YouTube. This exercise cannot verify real OAuth continuity, Cloudflare or production routing.

Return the two Workload-rs-check-*.txt and Rollback-rs-check-*.txt files created next to the scripts. Both must end with "PASS. Disposable resources removed." Review them before the SEC-01 outbound assessment.

For maintainers, regenerate using `python tests/desktop/package.py <existing-output-folder>`. The PowerShell mock in tests/desktop/mock.ps1 should be run beside both generated scripts in a disposable folder.

### Diagnostic rerun

The first AI-Agent run reported a generic Docker exec failure. The operator verified automatic cleanup. The initial harness discarded stderr and dropped buffered stdout on failure, so the original cause remains unknown. Transfer both revised files again. Confirm the report starts with `Start diagnostics-v3`. Run Workload first and proceed to Rollback only after a pass. Return the complete failed report if a step fails. No need to disable cleanup.

The revised scripts capture phase, operation, exit code, bounded filtered stdout and stderr, the final health error after retries, lab-only state and recent server logs before cleanup. Expected rollback faults have their own diagnostic entries. Only the final PASS establishes rehearsal success. Missing Docker output is explicitly reported. Review reports before sharing. Do not send raw environment, Docker inspection or credential dumps.

Windows PowerShell 5.1 native output capture and mocked failures for metrics, workload, health and smoke were verified locally. Both 176-test Python runs and the isolated Linux HTTP exercise passed. The operator subsequently confirmed both passes below.

### Diagnostics v3

AI-Agent reports cgroup v1 with cgroupfs and a simultaneous unified membership. Each probe resolves memory, CPU and PID paths separately from process membership and mountinfo. Explicit v1 controller membership takes precedence over the unified entry. The report identifies each controller version. Limits and usage are in bytes for memory and scratch, tasks for PIDs and microseconds for CPU quota and period. The quota ratio measures configured cores.

On v1, memory.current and memory.peak come from usage_in_bytes and max_usage_in_bytes. The [kernel memory controller documentation](https://docs.kernel.org/admin-guide/cgroup-v1/memory.html) describes failcnt as limit hits. Reclaim can succeed. under_oom is a snapshot, oom_kill_disable is configuration and oom_kill counts kills. No historical v2 OOM event count can be inferred from v1 state.

Unavailable readings remain null. Missing mandatory limits fail verification. Missing OOM or PID event evidence or a missing or positive v1 failcnt requires review after cleanup (exit 2). Missing optional peaks remain unknown. Observed OOM, OOM kills, PID denials, Docker OOMKilled, restarts and limit mismatches fail verification. Stop before rollback unless Workload ends in PASS.

Both 182-test runs passed locally, including one without network access. The PowerShell 5.1 mock verified review status and cleanup. Both packaged probes read the expected limits in an isolated local v2 service. The operator subsequently verified both scripts under v1 on AI-Agent.
