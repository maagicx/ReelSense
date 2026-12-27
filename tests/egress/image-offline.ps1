# For an approved disposable Docker Desktop engine only. No build, ports, env file or data volume.
param([Parameter(Mandatory=$true)][ValidatePattern('^sha256:[0-9a-f]{64}$')][string]$ImageId)
$ErrorActionPreference = 'Stop'
$endpoint = & docker.exe context inspect desktop-linux --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -or $endpoint -cne 'npipe:////./pipe/dockerDesktopLinuxEngine') { throw 'Local Desktop required' }
function Invoke-Lab {
    $ErrorActionPreference = 'Continue'
    $output = & docker.exe --context desktop-linux @args
    if ($LASTEXITCODE) { throw "Docker $($args[0]) failed" }
    return $output
}
$owner = "reelsense.guardtest=$([guid]::NewGuid().ToString('N'))"
$base = @('--label',$owner,'--pull=never','--network','none','--cap-drop','ALL',
          '--security-opt','no-new-privileges','--memory','256m','--cpus','1','--pids-limit','64')
foreach ($cap in 'SETPCAP','SETUID','SETGID','CHOWN','DAC_OVERRIDE','FOWNER') { $base += @('--cap-add',$cap) }
$guard = $base + @('--cap-add','NET_ADMIN')
$check = @($ImageId,'python','-I','-S','/app/egress_guard.py','check')
function Assert-Refusal($options) {
    $argv = @('run','--rm') + $options + $check
    $ErrorActionPreference = 'Continue'
    $lines = @(& docker.exe --context desktop-linux @argv 2>&1)
    if ($LASTEXITCODE -ne 1 -or !($lines -match 'ReelSense egress startup or verification failed') -or
        ($lines -match 'reelsense-egress-v1')) { throw 'Expected entrypoint refusal missing' }
}
function Assert-Ready($id, $expectedStarts) {
    for ($i = 0; $i -lt 20; $i++) {
        $state = Invoke-Lab container inspect --format '{{.State.Status}}' $id
        if ($state -ne 'running') { throw 'Probe exited early' }
        if (@(Invoke-Lab logs $id 2>$null | Where-Object { $_ -match 'Serving HTTP' }).Count -ge $expectedStarts) {
            $proof = Invoke-Lab exec -u app $id python -I -S /app/egress_guard.py check
            if ($proof -cne 'reelsense-egress-v1') { throw 'Guard verification failed' }
            $http = "import http.client as h; c=h.HTTPConnection('127.0.0.1',8010,timeout=2); c.request('GET','/'); c.getresponse()"
            $null = Invoke-Lab exec -u 65534:65534 $id python -I -S -c $http
            $null = Invoke-Lab exec -u app $id python -I -S -c "import socket as s; x=s.socket(); x.settimeout(1); raise SystemExit(int(x.connect_ex(('127.0.0.1',8010))==0))"
            return
        }
        Start-Sleep -Milliseconds 500
    }
    throw 'Probe readiness timeout'
}
try {
    Assert-Refusal $base
    Assert-Refusal ($guard + @('-e','REELSENSE_DENY_CIDRS=invalid'))
    foreach ($round in 1,2) {
        $argv = @('run','-d') + $guard + @($ImageId,'python','-u','-I','-S','-m','http.server','8010','--bind','127.0.0.1','--directory','/tmp')
        $id = Invoke-Lab @argv
        if ($id -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid disposable ID' }
        Assert-Ready $id 1
        $null = Invoke-Lab restart $id
        Assert-Ready $id 2
        $null = Invoke-Lab rm -f $id
    }
} finally {
    foreach ($id in @(Invoke-Lab ps -aq --no-trunc --filter "label=$owner")) {
        if ($id -cnotmatch '^[a-f0-9]{64}$') { throw 'Unexpected cleanup ID' }
        $null = Invoke-Lab rm -f $id
    }
}
Write-Host 'Integrated image offline checks passed'
