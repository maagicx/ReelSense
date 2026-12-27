# Run locally on the staging Docker Desktop host. No application calls.
param([ValidateRange(0,2147483647)][int]$HistoricalTtlSeconds = 0)
$ErrorActionPreference = 'Stop'
$stage = 'reelsense-server-auth'
$volume = 'transcribe-mcp-auth-data'
$expected = '05bada55ccbf424eb263afb6ba732df09c9f8d63'
$probe = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'retention_probe.py')

function Read-StageField([string]$template) {
    $field = docker container inspect --format $template $stage
    if ($LASTEXITCODE -or !$field) { throw 'Cannot identify staging container.' }
    return $field
}

$id = Read-StageField '{{.Id}}'
$image = Read-StageField '{{.Image}}'
$created = Read-StageField '{{.Created}}'
$mounts = Read-StageField '{{json .Mounts}}' | ConvertFrom-Json
$data = @($mounts | Where-Object { $_.Destination -eq '/data' })
if ($id -cnotmatch '^[a-f0-9]{64}$' -or $image -cnotmatch '^sha256:[a-f0-9]{64}$' -or
    $data.Count -ne 1 -or $data[0].Type -ne 'volume' -or $data[0].Name -cne $volume) {
    throw 'Unexpected staging container, image or data volume.'
}

# Only print an allowlisted result. No environment dump or provider imports.
$check = @'
import json, os, sys
from pathlib import Path
root = os.getenv("FASTMCP_HOME") or os.getenv("TMP_DIR", "/tmp")
path = Path(os.getenv("TRANSCRIPT_CACHE_PATH") or os.path.join(root,"transcript_cache.sqlite"))
if path.resolve() != Path("/data/transcript_cache.sqlite") or not path.is_file():
    sys.exit("Cache missing or nonstandard. Stop without creating a database.")
if json.loads(Path("/app/build-info.json").read_text()).get("git_commit") != sys.argv[1]:
    sys.exit("Staging revision changed. Verify the deployment cutoff.")
print(int(os.getenv("TRANSCRIPT_CACHE_TTL_S") or 604800))
'@
$ttl = $check | docker exec -i --user 10001 $id python -I -B - $expected
if ($LASTEXITCODE -or $ttl -notmatch '^[0-9]+$') { throw 'Staging cache preflight failed.' }
Write-Output "Staging created=$created current_ttl_seconds=$ttl"
$parameters = @($created)
if ($HistoricalTtlSeconds) {
    if ($HistoricalTtlSeconds -ne [int]$ttl) { throw 'TTL changed. Repeat without historical TTL.' }
    $parameters += @('--ttl',"$HistoricalTtlSeconds")
}
$probe | docker run --rm -i --pull=never --network none --read-only --user 10001 --cap-drop ALL --security-opt no-new-privileges --mount "type=volume,src=$volume,dst=/data,readonly,volume-nocopy" --entrypoint python $image -I -B - @parameters
if ($LASTEXITCODE) { throw 'Retention inconclusive. Keep the volume read-only.' }
Read-StageField 'Memory={{.HostConfig.Memory}} NanoCPUs={{.HostConfig.NanoCpus}} PidsLimit={{.HostConfig.PidsLimit}} OOMKilled={{.State.OOMKilled}} RestartCount={{.RestartCount}}'
docker stats --no-stream --format 'CPU={{.CPUPerc}} Memory={{.MemUsage}} PIDs={{.PIDs}}' $id
if ($LASTEXITCODE) { throw 'Cannot read staging stats.' }
docker exec --user 10001 $id df -h /scratch
if ($LASTEXITCODE) { throw 'Cannot inspect scratch usage.' }
docker exec --user 10001 $id sh -c 'for f in memory.current memory.peak memory.max memory.events pids.current pids.peak pids.max; do if [ -r /sys/fs/cgroup/$f ]; then echo "$f"; cat /sys/fs/cgroup/$f; fi; done'
if ($LASTEXITCODE -or (Read-StageField '{{.Id}}') -cne $id) { throw 'Incomplete counters or container changed during check.' }
