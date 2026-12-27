# Disposable SEC-01 capability pilot. Windows PowerShell 5.1.
param([string]$ReportDirectory = $PSScriptRoot, [switch]$EmptyDesktop)
$ErrorActionPreference = 'Stop'
$run = 'rs-egress-' + [guid]::NewGuid().ToString('N')
$owner = "reelsense.pilot=$run"
$tag = "${run}:probe"
$dir = Join-Path ([IO.Path]::GetTempPath()) $run
$report = Join-Path $ReportDirectory "$run.txt"
$program = @'
__PROGRAM__
'@
function Note([string]$line) {
    Write-Host $line
    Add-Content -LiteralPath $report -Encoding ASCII -Value $line
}
function Engine {
    $ErrorActionPreference = 'Continue'
    $out = @(& docker.exe --context desktop-linux @args 2>&1)
    $rc = $LASTEXITCODE
    if ($rc) {
        foreach ($row in @($out | Select-Object -Last 14)) {
            $line = "$row" -replace '(?i)https?://\S+','[url]' -replace '(?i)[A-Z]:[\\/].*','[path]'
            if ($line -notmatch '(?i)cookie|password|authorization|token|secret|api.key|bearer') {
                Note ($line.Substring(0,[Math]::Min(260,$line.Length)))
            }
        }
        throw "Docker $($args[0]) failed exit $rc"
    }
    $out | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] }
}
function Snapshot {
    if ($EmptyDesktop) {
        if (@(Engine ps -q).Count) { throw 'Standalone mode requires an idle empty engine' }
        return 'empty'
    }
    $format = '{{.Id}} {{.Image}} {{.State.Status}} {{.State.StartedAt}} {{.RestartCount}} {{json .NetworkSettings.Networks}}'
    foreach ($target in 'reelsense-server','reelsense-server-auth','reelsense-tunnel','n8n','quantix-worker','wa-proxy') {
        $row = Engine container inspect --format $format $target
        if ($row -notmatch '^[a-f0-9]{64} sha256:[a-f0-9]{64} running ') { throw "Check service state for $target" }
        $row
    }
}
function Exercise($mode) {
    Note "Start $mode"
    $network = 'none'
    $extra = @()
    if ($mode -eq 'online') { $network = $run }
    if ($mode -eq 'offline') {
        $extra = @('--sysctl','net.ipv6.conf.lo.disable_ipv6=0')
    }
    $params = @('run','--pull=never','--rm','--network',$network,'--label',$owner,
        '--security-opt','no-new-privileges','--cap-drop','ALL','--cap-add','NET_ADMIN',
        '--cap-add','SETUID','--cap-add','SETGID','--cap-add','SETPCAP','--cap-add','NET_BIND_SERVICE',
        '--cpus','2','--cpu-shares','128','--memory','768m','--memory-swap','768m',
        '--pids-limit','128','--read-only','--no-healthcheck',
        '--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777','-e','HOME=/tmp')
    $params += $extra + @('--entrypoint','python',$tag,'-Bu','/pilot.py',$mode)
    $ErrorActionPreference = 'Continue'
    $lines = @(& docker.exe --context desktop-linux @params 2>&1)
    $rc = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    foreach ($row in $lines) {
        $line = "$row" -replace '(?i)https?://\S+','[url]' -replace '(?i)[A-Z]:[\\/].*','[path]'
        if ($line -notmatch '(?i)cookie|password|authorization|token|secret|api.key|bearer') {
            Note ($line.Substring(0,[Math]::Min(260,$line.Length)))
        }
    }
    if ($mode -eq 'fault') {
        if ($rc -ne 42 -or !($lines -contains 'EXPECTED_REFUSAL') -or ($lines -match 'privilege checks|PUBLIC_OK')) {
            throw "Invalid-policy gate failed exit $rc"
        }
    } else {
        $marker = if ($mode -eq 'offline') { '^OFFLINE_OK ' } else { '^PUBLIC_OK ' }
        if ($rc -or !($lines -match $marker) -or !($lines -match '^privilege checks passed uid 10001$')) {
            throw "Exercise $mode failed exit $rc"
        }
    }
}
Note "SEC-01 disposable pilot v1 $run"
$endpoint = & docker.exe context inspect desktop-linux --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -or $endpoint -cne 'npipe:////./pipe/dockerDesktopLinuxEngine') { throw 'Local Linux Desktop pipe required' }
if ((Engine info --format '{{.OSType}}') -ne 'linux') { throw 'Linux containers required' }
Note "Engine $(Engine version --format '{{.Server.Version}}')"
$before = @(Snapshot)
if ($EmptyDesktop) {
    Note 'Standalone empty Desktop only. No ReelSense image or unrelated services.'
    $from = 'python:3.12-slim'
    $setup = @"
COPY --from=denoland/deno:bin-2.9.8 /deno /usr/local/bin/deno
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && python -m pip install --no-cache-dir "yt-dlp[default,curl-cffi]==2026.11.4.232659.dev0" "yt-dlp-ejs==0.8.0" "curl-cffi==0.17.0"
"@
} else {
    $setup = 'RUN python -c "import json; assert json.load(open(''/app/build-info.json''))[''git_commit'']==''05bada55ccbf424eb263afb6ba732df09c9f8d63''"'
    $base = Engine container inspect --format '{{.Image}}' reelsense-server-auth
    $from = 'reelsense-server:auth'
    if (!$from -or (Engine image inspect --format '{{.Id}}' $from) -cne $base) { throw 'Need a local tag for the staging image' }
}
$created = $false
$issues = @()
$null = New-Item -Type Directory -Path $dir
try {
    if (!$EmptyDesktop) {
    $mem = Engine run --rm --pull=never --network none --label $owner --cap-drop ALL --read-only --memory 64m --entrypoint cat $base /proc/meminfo
    if (($mem -match '^MemAvailable:')[0] -notmatch '^MemAvailable:\s+(\d+)' -or [long]$Matches[1] -lt 4194304) {
        throw 'Require 4 GiB free inside Docker VM'
    }
    }
    $recipe = @"
FROM $from
USER root
RUN apt-get -o Acquire::Retries=1 update && apt-get install -y --no-install-recommends nftables iproute2 && rm -rf /var/lib/apt/lists/*
$setup
COPY pilot.py /pilot.py
"@
    [IO.File]::WriteAllText((Join-Path $dir 'Dockerfile'),$recipe,[Text.Encoding]::ASCII)
    [IO.File]::WriteAllText((Join-Path $dir 'pilot.py'),$program,[Text.Encoding]::ASCII)
    Note 'Building disposable image with Debian network tools'
    $null = Engine build --pull=false --label $owner --tag $tag $dir
    if (!$EmptyDesktop -and (Engine image inspect --format '{{.Id}}' $from) -cne $base) { throw 'Staging image changed' }
    $null = Engine run --rm --pull=never --network none --label $owner --cap-drop ALL --read-only --entrypoint nft $tag --version | ForEach-Object { Note $_ }
    Exercise fault
    Exercise offline
    Exercise offline
    $networkID = Engine network create --driver bridge --label $owner $run
    $created = $true
    Exercise online
} catch {
    Note "Stopped $($_.Exception.Message)"
    throw
} finally {
    try {
        $ids = @(Engine ps -aq --no-trunc --filter "label=$owner")
        foreach ($id in $ids) {
            if ($id -cnotmatch '^[a-f0-9]{64}$') { throw 'Unexpected pilot ID' }
            $null = Engine rm -f $id
        }
    } catch { $issues += 'containers' }
    if ($created) {
        try { $null = Engine network rm $networkID } catch { $issues += 'network' }
    }
    try {
        if (@(Engine image ls -q --filter "label=$owner" --filter "reference=$tag").Count) {
            $null = Engine image rm $tag
        }
    } catch { $issues += 'image' }
    try {
        foreach ($file in 'Dockerfile','pilot.py') {
            $path = Join-Path $dir $file
            if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path }
        }
        [IO.Directory]::Delete($dir)
    } catch { $issues += 'temporary files' }
    try {
        $after = @(Snapshot)
        if (Compare-Object $before $after) { $issues += 'service drift' }
        elseif ($EmptyDesktop) { Note 'Empty Desktop verified' }
        else { Note 'Six services unchanged by identity, image, state, start time, restarts and networks' }
    } catch { $issues += 'service verification' }
    if ($issues.Count) {
        Note "Review required $($issues -join ', ')"
        throw 'Check pilot report'
    }
    Note 'Disposable cleanup completed. Docker build cache retained.'
}
Note 'PASS capability probes only. Review measurements before any integration.'
