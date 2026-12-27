# Self-contained Windows PowerShell 5.1 rehearsal. Only local Docker Desktop.
param([string]$ReportDirectory = $PSScriptRoot)
$ErrorActionPreference = 'Stop'
$case = '__CASE__'
$label = 'reelsense.lab'
$name = 'rs-check-' + [guid]::NewGuid().ToString('N')
$owner = "$label=$name"
$bridge = "$name-net"
$volume = "$name-data"
$port = __PORT__
$work = Join-Path ([IO.Path]::GetTempPath()) $name
$report = Join-Path $ReportDirectory "$case-$name.txt"
$tags = New-Object 'System.Collections.Generic.List[string]'
$program = @'
__APPLICATION__
'@
function Log-Lab([string]$line) {
    Write-Host $line
    Add-Content -LiteralPath $report -Value $line -Encoding ASCII
}
function Safe-Line([string]$line) {
    $line = $line -replace '[\x00-\x1f\x7f]', ' '
    if ($line -match '(?i)authorization|bearer\s|api[_-]?key|token|secret|password|signing[_-]?key|cookie|private.key|--env|\s-e\s|eyJ[\w-]+\.|transcript["'']?\s*[:=]') {
        return '[sensitive line suppressed]'
    }
    $line = $line -replace '(?i)https?://[^\s"''<>]+','[url]' -replace '(?i)[A-Z]:[\\/][^"]+','[local path]'
    $line = $line -replace '[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+','[email]' -replace '[A-Za-z0-9_-]{36,}', '[id]'
    return $line.Substring(0, [Math]::Min(400, $line.Length))
}
function Write-Evidence($kind, $items) {
    foreach ($line in @($items | Select-Object -Last 40)) {
        if ($null -ne $line) { Log-Lab "  $kind $(Safe-Line ([string]$line))" }
    }
}
function Invoke-Engine {
    # Windows PowerShell 5.1 wraps redirected native stderr in ErrorRecord.
    $ErrorActionPreference = 'Continue'
    $records = @(& docker.exe --context desktop-linux @args 2>&1)
    $exitCode = $LASTEXITCODE
    $stdout = @($records | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] })
    if ($exitCode -ne 0) {
        $action = [string]$args[0]
        if ($action -eq 'exec') { $action += " $($args[-1])" }
        elseif ($action -in 'container','volume','network','image') { $action += " $($args[1])" }
        $err = [Exception]::new("Docker $action failed (exit $exitCode).")
        $err.Data['stdout'] = $stdout
        $err.Data['stderr'] = @($records | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] } |
            ForEach-Object { $_.Exception.Message })
        $err.Data['exit'] = $exitCode
        throw $err
    }
    return $stdout
}
function Write-Failure($failure, $id, $phase) {
    # Evidence collection must never prevent rollback or replace the first error.
    try {
        $err = $failure.Exception
        Log-Lab "Diagnostic phase=$phase line=$($failure.InvocationInfo.ScriptLineNumber) $(Safe-Line $err.Message)"
        if ($err.Data.Contains('exit')) {
            Write-Evidence 'stdout' $err.Data['stdout']
            Write-Evidence 'stderr' $err.Data['stderr']
            if (!$err.Data['stdout'] -and !$err.Data['stderr']) { Log-Lab '  Docker returned no output.' }
        }
        if ($id -cnotmatch '^[a-f0-9]{64}$' -or !$id) { return }
        $owned = Get-LabId $id
        if ($owned -cne $id) { return }
        $summary = Invoke-Engine container inspect --format 'status={{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}} restarts={{.RestartCount}}' $owned
        Log-Lab "  Lab $($id.Substring(0,12)) $summary"
        $ErrorActionPreference = 'Continue'
        $tail = @(& docker.exe --context desktop-linux logs --tail 35 $owned 2>&1)
        Write-Evidence 'server' $tail
    } catch { Write-Warning 'Additional lab diagnostics unavailable. Continuing recovery.' }
}
function Check-Lab($ok, $message) {
    if (!$ok) { throw $message }
}
function Get-LabId($ref) {
    $value = Invoke-Engine container inspect --format '{{.Id}}' $ref
    Check-Lab ($value -cmatch '^[a-f0-9]{64}$') 'Missing container ID.'
    $labels = Invoke-Engine container inspect --format '{{json .Config.Labels}}' $value | ConvertFrom-Json
    Check-Lab ($labels.$label -ceq $name) 'Unexpected container owner.'
    return $value
}
function Assert-Memberships($id, $expected) {
    $null = Get-LabId $id
    $map = Invoke-Engine container inspect --format '{{json .NetworkSettings.Networks}}' $id | ConvertFrom-Json
    $members = @($map.PSObject.Properties.Name)
    Check-Lab ($members.Count -eq 1 -and $members[0] -ceq $bridge) 'Network drift.'
    $mounts = @(Invoke-Engine container inspect --format '{{json .Mounts}}' $id | ConvertFrom-Json)
    $data = @($mounts | Where-Object { $_.Destination -eq '/data' })
    Check-Lab ($data.Count -eq 1 -and $data[0].Name -ceq $volume) 'Volume drift.'
    Check-Lab (!(Invoke-Engine port $id)) 'Unexpected published port.'
}
function Invoke-Client($id, $operation) {
    $null = Get-LabId $id
    if ($operation -ne 'health') { Log-Lab "Client step=$operation container=$($id.Substring(0,12))" }
    Invoke-Engine exec --user 10001 $id python -u -B /app/lab.py $operation
}
function Wait-Healthy($container, $expected, $port) {
    $script:diagnosticId = $container
    for ($i = 0; $i -lt 30; $i++) {
        $state = Invoke-Engine container inspect --format '{{.Image}}:{{.State.Running}}' $container
        if ($state -cne "${expected}:true") { throw 'Unexpected container image or state.' }
        try { $null = Invoke-Client $container health; return } catch {
            if ($i -eq 29) { throw }
            Start-Sleep -Seconds 1
        }
    }
}
function Start-Fixture {
    $create = @('create','--name',$name,'--network',$bridge) + $limits + $settings +
        @('-v',"${volume}:/data",$base,'python','-B','/app/lab.py','serve')
    $id = Invoke-Engine @create
    $script:diagnosticId = Get-LabId $id
    $null = Invoke-Engine cp (Join-Path $work 'lab.py') "${id}:/app/lab.py"
    $null = Invoke-Engine start $id
    Wait-Healthy $id $base $port
    Assert-Memberships $id @($bridge)
    return $id
}
function Show-Metrics($id) {
    $state = Invoke-Engine container inspect --format '{{.State.OOMKilled}}:{{.RestartCount}}' $id
    Check-Lab ($state -eq 'false:0') 'OOM or unexpected restart.'
    Log-Lab "Docker OOMKilled:RestartCount=$state"
    $result = @(Invoke-Client $id metrics)
    $seen = $false
    foreach ($line in $result) {
        Log-Lab $line
        $panel = $line | ConvertFrom-Json
        if ($panel.PSObject.Properties.Name -contains 'review') {
            $seen = $true
            if ($panel.review.Count) {
                $script:needsReview = $true
                Log-Lab "REVIEW missing safety counters or memory limit hits: $($panel.review -join ', ')"
            }
        }
    }
    Check-Lab $seen 'Missing metrics assessment.'
}
__ROLLBACK__
function Clear-Lab {
    $issues = @()
    foreach ($id in @(Invoke-Engine ps -aq --no-trunc --filter "label=$owner")) {
        try {
            $owned = Get-LabId $id
            $null = Invoke-Engine rm -f $owned
        } catch { Write-Failure $_ $id cleanup; $issues += 'container' }
    }
    foreach ($tag in $tags) {
        if ($tag -cnotlike "${name}:*") { throw 'Unexpected image tag.' }
        try {
            if (@(Invoke-Engine image ls --filter "reference=$tag" --format '{{.Tag}}').Count) {
                $null = Invoke-Engine image rm $tag
            }
        } catch { Write-Failure $_ $null cleanup; $issues += $tag }
    }
    foreach ($kind in 'network','volume') {
        try {
            $target = if ($kind -eq 'network') { $bridge } else { $volume }
            $resources = @(Invoke-Engine $kind ls --filter "label=$owner" --format '{{.Name}}')
            if ($resources -ccontains $target) { $null = Invoke-Engine $kind rm $target }
        } catch { Write-Failure $_ $null cleanup; $issues += $kind }
    }
    if ($issues.Count) { throw "Cleanup incomplete for $name. Inspect only label $owner." }
}
$null = New-Item -ItemType Directory -Path $work
try {
    $script:needsReview = $false
    $script:phase = 'setup'
    $script:diagnosticId = $null
    Log-Lab "Start diagnostics-v3 $case $name at $([DateTime]::UtcNow.ToString('o'))"
    $endpoint = & docker.exe context inspect desktop-linux --format '{{.Endpoints.docker.Host}}'
    Check-Lab ($LASTEXITCODE -eq 0 -and $endpoint -ceq 'npipe:////./pipe/dockerDesktopLinuxEngine') 'Local Docker Desktop Linux context required.'
    Check-Lab ((Invoke-Engine info --format '{{.OSType}}') -eq 'linux') 'Linux engine required.'
    $base = Invoke-Engine container inspect --format '{{.Image}}' reelsense-server-auth
    Check-Lab ($base -cmatch '^sha256:[a-f0-9]{64}$') 'Expected local staging image.'
    $meta = Invoke-Engine run --rm --pull=never --network none --label $owner --memory 128m --cpus 0.5 --entrypoint cat $base /app/build-info.json | ConvertFrom-Json
    Check-Lab ($meta.git_commit -ceq '05bada55ccbf424eb263afb6ba732df09c9f8d63') 'Unexpected image revision.'
    $ram = Invoke-Engine run --rm --pull=never --network none --label $owner --memory 128m --cpus 0.5 --entrypoint cat $base /proc/meminfo
    $available = ($ram | Where-Object { $_ -match '^MemAvailable:' })
    Check-Lab ($available -match '^MemAvailable:\s+([0-9]+)' -and [long]$Matches[1] -ge 4194304) 'Require at least 4 GiB available inside Desktop VM.'
    Log-Lab "Revision $($meta.git_commit) local port $port inside disposable container only"
    [IO.File]::WriteAllText((Join-Path $work 'lab.py'),$program,[Text.Encoding]::ASCII)
    $limits = @('--label',$owner,'--pull=never','--init','--cpu-shares','128','--cpus','4','--memory','6g','--memory-swap','6g',
        '--pids-limit','256','--tmpfs','/scratch:rw,noexec,nosuid,nodev,size=2g,uid=10001,gid=10001,mode=0700',
        '--log-driver','json-file','--log-opt','max-size=2m','--log-opt','max-file=2')
    $settings = @()
    foreach ($setting in @('DEPLOYMENT_ENV=test','AUTH_PROVIDER=google','AUTH_CLIENT_ID=lab','AUTH_CLIENT_SECRET=lab',
        'ALLOWED_USERS=lab@example.org','PUBLIC_URL=https://example.org','DEEPGRAM_API_KEY=lab',
        ('MCP_JWT_SIGNING_KEY=' + [guid]::NewGuid().ToString('N') + 'lab-only'),
        'CONCURRENCY=2','MAX_WAITING=10','MAX_OUTSTANDING_PER_USER=4','CACHE_POLICY=private',
        'FRAME_DOWNLOAD_MAX_MB=256','DOWNLOAD_MAX_MB=512','TMP_DIR=/scratch','TMPDIR=/scratch',
        "LAB_PORT=$port",'NO_PROXY=127.0.0.1,localhost')) {
        $settings += @('-e',$setting)
    }
    $null = Invoke-Engine network create --internal --driver bridge --label $owner $bridge
    $null = Invoke-Engine volume create --label $owner $volume
    __PREPARE__
    $old = Start-Fixture
    Log-Lab 'Private application ready. No external APIs or OAuth credentials.'
    $script:phase = 'initial-metrics'
    Show-Metrics $old
    $script:phase = 'exercise'
    __RUN__
} catch {
    Write-Failure $_ $script:diagnosticId "$case/$script:phase"
    Log-Lab "FAILED $(Safe-Line $_.Exception.Message)"
    throw
} finally {
    try {
        Clear-Lab
        Log-Lab 'Disposable Docker cleanup completed.'
    } catch {
        Write-Failure $_ $null cleanup
        throw
    } finally {
        if (Test-Path -LiteralPath (Join-Path $work 'lab.py')) {
            Remove-Item -LiteralPath (Join-Path $work 'lab.py')
        }
        Remove-Item -LiteralPath $work
    }
}
if ($script:needsReview) {
    Log-Lab 'REVIEW REQUIRED. Exercise completed and resources removed. Resource evidence needs review.'
    exit 2
}
Log-Lab 'PASS. Disposable resources removed.'
