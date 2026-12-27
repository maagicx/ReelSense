# Windows PowerShell 5.1. Offline embedded build context, network needed for dependencies and public checks.
param([switch]$EmptyDesktop, [switch]$ShowRoutes, [switch]$ValidateOnly,
      [string]$ReportDirectory=$PSScriptRoot)
$ErrorActionPreference='Stop'
$label='reelsense.lab'
$name='rs-integrated-' + [guid]::NewGuid().ToString('N')
$owner="$label=$name"
$bridge="$name-private"
$online="$name-public"
$volume="$name-data"
$tags=New-Object 'System.Collections.Generic.List[string]'
$report=Join-Path $ReportDirectory "$name.txt"
$work=Join-Path ([IO.Path]::GetTempPath()) $name
$source=Join-Path $work 'source'
$phase='extract'
$needsReview=$false
$diagnosticId=$null
$port=8010
$payload=@'
__PAYLOAD__
'@
__HELPERS__
function Phase($step) {
    $script:phase=$step
    $script:diagnosticId=$null
    Log-Lab "STEP $step $([DateTime]::UtcNow.ToString('o'))"
}
function Snapshot {
    if ($EmptyDesktop) {
        Check-Lab (!@(Invoke-Engine ps -q).Count) 'EmptyDesktop requires no running containers.'
        return 'empty'
    }
    foreach ($ref in 'reelsense-server','reelsense-server-auth','reelsense-tunnel','n8n','quantix-worker','wa-proxy') {
        $line=Invoke-Engine container inspect --format '{{.Id}} {{.Image}} {{.State.Status}} {{.State.StartedAt}} {{.RestartCount}} {{json .NetworkSettings.Networks}}' $ref
        Check-Lab ($line -match '^[a-f0-9]{64} sha256:[a-f0-9]{64} running ') "Check $ref status"
        $line
    }
}
function Add-File($id,$file,$dest) {
    $owned=Get-LabId $id
    $null=Invoke-Engine cp (Join-Path $work $file) "${owned}:/app/$dest"
}
function New-Probe($options) {
    $cmd=@('create','--pull=never','--label',$owner) + $options
    $id=Get-LabId (Invoke-Engine @cmd)
    $script:diagnosticId=$id
    return $id
}
function Remove-Probe($id) {
    $null=Invoke-Engine rm -f (Get-LabId $id)
    $script:diagnosticId=$null
}
function Run-Probe($id,$expected) {
    $null=Invoke-Engine start (Get-LabId $id)
    $rc=Invoke-Engine wait $id
    $ErrorActionPreference='Continue'
    $rows=@(& docker.exe --context desktop-linux logs $id 2>&1 | ForEach-Object { "$_" })
    if ($LASTEXITCODE -or $rc -ne "$expected") {
        Write-Evidence 'result' $rows
        throw "Expected exit $expected, observed $rc"
    }
    return $rows
}
function Build-Lab($role) {
    $tag="${name}:$role"
    $tags.Add($tag)
    $null=Invoke-Engine build --progress=plain --pull=false --build-arg 'GIT_SHA=' --label $owner --label "reelsense.snapshot=__SOURCE__" --label "reelsense.role=$role" -t $tag $source
    $id=Get-ImageId $tag
    $info=Invoke-Engine image inspect --format '{{json .Config.Labels}}' $id | ConvertFrom-Json
    Check-Lab ($info.'reelsense.snapshot' -ceq '__SOURCE__' -and $info.'reelsense.egress' -ceq 'v1' -and $info.$label -ceq $name) 'Image label mismatch'
    $meta=Invoke-Engine run --rm --pull=never --network none --label $owner --cap-drop ALL --entrypoint cat $id /app/build-info.json | ConvertFrom-Json
    Check-Lab ($null -eq $meta.git_commit -and $meta.build_date_utc) 'Dirty image misidentified'
    Log-Lab "Image $role $id built=$($meta.build_date_utc) git_commit=null"
    return $id
}
function Review-Routes {
    try {
        $rows=@(Get-NetRoute -PolicyStore ActiveStore -ErrorAction Stop |
            Where-Object { $_.DestinationPrefix -notin '0.0.0.0/0','::/0' } |
            Select-Object -ExpandProperty DestinationPrefix -Unique)
        Check-Lab ($rows.Count -gt 0) 'No route inventory'
        $winCount=$rows.Count
        foreach ($net in @(Invoke-Engine network ls -q)) {
            if ($net -cnotmatch '^[a-f0-9]{12,64}$') { throw 'Network ID invalid' }
            $cfg=Invoke-Engine network inspect --format '{{json .IPAM.Config}}' $net | ConvertFrom-Json
            foreach ($block in $cfg) {
                if ($block.Subnet) { $rows+=@([string]$block.Subnet) }
            }
        }
        $path=Join-Path $work 'routes.txt'
        [IO.File]::WriteAllLines($path,[string[]]$rows,[Text.Encoding]::ASCII)
        $id=New-Probe (@('--network','none','--entrypoint','python','--user','10001','--cap-drop','ALL',$base,'/app/inspect_lab.py','routes'))
        Add-File $id 'inspect_lab.py' 'inspect_lab.py'
        $null=Invoke-Engine cp $path "${id}:/tmp/lab-routes"
        $result=Run-Probe $id 0 | ConvertFrom-Json
        Check-Lab ($result.total -eq $rows.Count) 'Route count mismatch'
        Log-Lab "Windows active non-default routes=$winCount Docker subnets=$($rows.Count-$winCount) additional review=$($result.review.Count)"
        if ($result.review.Count) {
            $script:needsReview=$true
            Log-Lab 'Review public, VPN or local routes with the operator before setting REELSENSE_DENY_CIDRS.'
            if ($ShowRoutes) {
                foreach ($idx in $result.review) { Write-Host "LOCAL ONLY: $($rows[$idx])" }
            }
        }
        Remove-Probe $id
    } catch {
        $script:needsReview=$true
        Log-Lab 'Route review unavailable. Check Get-NetRoute access and manually review VPN and LAN routes.'
    }
}
function Refusal($kind) {
    $opts=@('--network','none','--memory','256m','--cpus','1','--pids-limit','64')+$guard
    if ($kind -eq 'install') { $opts += @('-e','REELSENSE_DENY_CIDRS=invalid') }
    $id=New-Probe ($opts + @($base,'python','-c',"print('UNSAFE_READY')"))
    if ($kind -eq 'verify') {
        # In this stopped clone only, retain a nonempty bounding set to exercise real verify_process.
        $scriptText=[IO.File]::ReadAllText((Join-Path $source 'storage-init.sh'))
        Check-Lab ($scriptText.Contains('--bounding-set=-all')) 'Storage initializer changed'
        $scriptText="echo INJECT_VERIFY`n"+$scriptText.Replace('--bounding-set=-all','')
        [IO.File]::WriteAllText((Join-Path $work 'fault.sh'),$scriptText,[Text.Encoding]::ASCII)
        Add-File $id 'fault.sh' 'storage-init.sh'
    }
    $out=@(Run-Probe $id 1)
    Check-Lab (($out -match 'ReelSense egress startup or verification failed') -and !($out -match 'UNSAFE_READY')) "Missing $kind refusal"
    if ($kind -eq 'verify') { Check-Lab ($out -contains 'INJECT_VERIFY') 'Verification fault not reached' }
    Log-Lab "PASS $kind refused before command"
    Remove-Probe $id
}
function Wait-Healthy($container,$expected,$port,$guarded=$true) {
    $script:diagnosticId=Get-LabId $container
    Assert-Memberships $container @($bridge)
    for ($i=0; $i -lt 45; $i++) {
        $state=Invoke-Engine container inspect --format '{{.Image}}:{{.State.Running}}' $container
        Check-Lab ($state -ceq "${expected}:true") 'Unexpected image or state'
        try {
            $r=Invoke-Engine exec -u 65534:65534 $container python -I -S -c "import http.client as h;c=h.HTTPConnection('127.0.0.1',8010,timeout=3);c.request('GET','/healthz');r=c.getresponse();assert r.status==200 and r.read()==b'ok';print('healthy')"
            Check-Lab ($r -ceq 'healthy') 'Local health failed'
            break
        } catch { if ($i -eq 44) { throw }; Start-Sleep -Seconds 1 }
    }
    $r=Invoke-Engine exec -u app $client python /app/inspect_lab.py health $name
    Check-Lab ($r -ceq 'HEALTH_OK') 'Simulated tunnel failed'
    if ($guarded) {
        $proof=Invoke-Engine exec -u app $container python -I -S /app/egress_guard.py check
        Check-Lab ($proof -ceq 'reelsense-egress-v1') 'Egress check failed'
    }
}
function Counter($id) {
    # Read only this owned test namespace's aggregate packet counter.
    $owned=Get-LabId $id
    $j=Invoke-Engine exec $owned /usr/sbin/nft -j list counter inet reelsense denied | ConvertFrom-Json
    $n=@($j.nftables | Where-Object { $_.counter.name -eq 'denied' })
    Check-Lab ($n.Count -eq 1 -and $null -ne $n[0].counter.packets) 'Missing nft counter'
    return [long]$n[0].counter.packets
}
function Guarded-State($id,$operation) {
    Add-File $id 'inspect_lab.py' 'inspect_lab.py'
    $r=Invoke-Engine exec -u app $id python /app/inspect_lab.py process $operation $name
    Check-Lab ($r -ceq 'UID10001_STORAGE_PID1_APP_OK') 'Privilege/storage mismatch'
    foreach ($ip in $addresses) {
        $before=Counter $id
        $null=Invoke-Engine exec -u app $id python /app/inspect_lab.py deny $ip
        Check-Lab ((Counter $id) -gt $before) 'No nft denial for controlled destination'
    }
    $hits=@(Invoke-Engine logs $sink)
    Check-Lab (@($hits -match '^CONTROL$').Count -eq 2 -and !($hits -match 'UNEXPECTED_HIT')) 'Unexpected private sink result'
    Log-Lab "PASS health local + peer, PID1/app capabilities, storage=$operation, IPv4/IPv6 denied with counters and zero sink hits"
}
function Switch-Test($old,$previous,$previousGuarded,$candidate,$fault) {
    $oldName=$name
    $nonce=[guid]::NewGuid().ToString('N')
    $wasRunning=$true
    $original=@($bridge)
    $script:reached=$false
    $null=Get-LabId $old
    Check-Lab ((Invoke-Engine container inspect --format '{{.Image}}' $old) -ceq $previous) 'Predecessor image mismatch'
    $null=Invoke-Engine tag $previous $image
__CUTOVER__
}
function Exercise-Rollback($old,$previous,$previousGuarded,$candidate) {
    $failed=$false
    try { Switch-Test $old $previous $previousGuarded $candidate $true }
    catch {
        if (!$script:reached -or $_.Exception.Message -ne 'Release failed.') { throw }
        $failed=$true
    }
    Check-Lab ($failed -and (Get-LabId $name) -ceq $old -and (Get-ImageId $image) -ceq $previous -and (Get-ImageId "${name}:prev") -ceq $previous) 'Failed to restore exact identity'
    Wait-Healthy $old $previous $port $previousGuarded
    if ($previousGuarded) { Guarded-State $old verify }
    else {
        $r=Invoke-Engine exec -u app $old cat /data/storage-proof
        Check-Lab ($r -ceq $name) 'Lost legacy volume'
    }
    Log-Lab "PASS exact rollback after injected smoke rejection. Guarded predecessor=$previousGuarded"
}
$null=New-Item -Type Directory -Path $work
$beforeServices=$null
$cleanupProblems=@()
try {
    Log-Lab "SEC-01 integrated v2 run=$name UTC=$([DateTime]::UtcNow.ToString('o'))"
    Log-Lab 'Uncommitted source SHA256=__SOURCE__ parent=__PARENT__'
    $blob=[Convert]::FromBase64String($payload)
    $sha=[Security.Cryptography.SHA256]::Create()
    $digest=[BitConverter]::ToString($sha.ComputeHash($blob)).Replace('-','').ToLowerInvariant()
    Check-Lab ($digest -ceq '__ZIPHASH__') 'Embedded archive checksum failed'
    $archive=Join-Path $work 'payload.zip'
    [IO.File]::WriteAllBytes($archive,$blob)
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($archive,$work)
    if ($ValidateOnly) { Log-Lab 'PASS embedded archive only. Docker not invoked.'; return }
    Phase 'Desktop preflight'
    $endpoint=& docker.exe context inspect desktop-linux --format '{{.Endpoints.docker.Host}}'
    Check-Lab ($LASTEXITCODE -eq 0 -and $endpoint -ceq 'npipe:////./pipe/dockerDesktopLinuxEngine') 'Local Desktop Linux engine required'
    Check-Lab ((Invoke-Engine info --format '{{.OSType}}') -ceq 'linux') 'Expected Linux engine'
    $beforeServices=@(Snapshot)
    Log-Lab "Docker $(Invoke-Engine version --format '{{.Server.Version}}') cgroup=$(Invoke-Engine info --format '{{.CgroupVersion}}') empty=$EmptyDesktop"
__GUARD__
    $limits=@('--label',$owner,'--pull=never','--cpu-shares','128','--cpus','4','--memory','6g','--memory-swap','6g','--pids-limit','256',
        '--tmpfs','/scratch:rw,noexec,nosuid,nodev,size=2g,uid=10001,gid=10001,mode=0700',
        '--log-driver','json-file','--log-opt','max-size=2m','--log-opt','max-file=2')
    $settings=@()
    foreach ($v in @('DEPLOYMENT_ENV=test','AUTH_PROVIDER=google','AUTH_CLIENT_ID=lab','AUTH_CLIENT_SECRET=lab',
        'ALLOWED_USERS=lab@example.org','PUBLIC_URL=https://example.org','DEEPGRAM_API_KEY=lab',
        ('MCP_JWT_SIGNING_KEY=' + [guid]::NewGuid().ToString('N') + 'lab-only'),'CONCURRENCY=2','MAX_WAITING=10',
        'MAX_OUTSTANDING_PER_USER=4','CACHE_POLICY=private','FRAME_DOWNLOAD_MAX_MB=256','DOWNLOAD_MAX_MB=512',
        'TMP_DIR=/scratch','TMPDIR=/scratch','LAB_PORT=8010','NO_PROXY=*','no_proxy=*')) { $settings+=@('-e',$v) }
    $image="${name}:current"
    $tags.Add($image)
    $tags.Add("${name}:prev")
    Phase 'Build exact uncommitted Dockerfile and offline regressions'
    $base=Build-Lab 'integrated'
    $second=Build-Lab 'replacement'
    Check-Lab ($base -cne $second) 'Replacement identity not distinct'
    $ram=Invoke-Engine run --rm --pull=never --network none --label $owner --cap-drop ALL --entrypoint cat $base /proc/meminfo
    $free=$ram | Where-Object {$_ -match '^MemAvailable:'}
    Check-Lab ($free -match '^MemAvailable:\s+([0-9]+)' -and [long]$Matches[1] -ge 4194304) 'Require 4 GiB VM memory available'
    Phase 'Read-only Windows route review'
    Review-Routes
    Phase 'Fail closed'
    Refusal 'install'
    Refusal 'verify'
    $negative=@('run','--rm','--network','none')+$limits+@('--cap-drop','ALL',$base,'python','-c',"print('UNSAFE_READY')")
    $refused=$false
    try { $null=Invoke-Engine @negative }
    catch {
        if ($_.Exception.Data['exit'] -ne 1 -or !($_.Exception.Data['stderr'] -match 'ReelSense egress startup or verification failed')) { throw }
        $refused=$true
    }
    Check-Lab $refused 'Missing NET_ADMIN unexpectedly accepted'
    Log-Lab 'PASS missing capability rejected'
    $positive=@('run','--rm','--network','none')+$limits+$guard+@($base,'python','-I','-S','/app/egress_guard.py','check')
    Check-Lab ((Invoke-Engine @positive) -ceq 'reelsense-egress-v1') 'Valid recovery failed'
    Phase 'Internal-only dual-stack controlled peer and simulated tunnel'
    $null=Invoke-Engine network create --driver bridge --internal --ipv6 --label $owner $bridge
    $null=Invoke-Engine volume create --label $owner $volume
    $peer=@('--network',$bridge,'--cap-drop','ALL','--security-opt','no-new-privileges','--memory','128m','--cpus','0.5','--pids-limit','32','--entrypoint','python')
    $sink=New-Probe ($peer+@('--cap-add','NET_BIND_SERVICE',$base,'-u','/app/inspect_lab.py','sink'))
    Add-File $sink 'inspect_lab.py' 'inspect_lab.py'
    $null=Invoke-Engine start $sink
    $client=New-Probe ($peer+@('--user','10001',$base,'-c','import time;time.sleep(3600)'))
    Add-File $client 'inspect_lab.py' 'inspect_lab.py'
    $null=Invoke-Engine start $client
    $nets=Invoke-Engine container inspect --format '{{json .NetworkSettings.Networks}}' $sink | ConvertFrom-Json
    for ($n=0; $n -lt 20; $n++) {
        if (@(Invoke-Engine logs $sink) -contains 'SINK_READY') { break }
        Start-Sleep -Milliseconds 250
    }
    Check-Lab ($n -lt 20) 'Dual-stack sink unavailable'
    $addresses=@($nets.$bridge.IPAddress,$nets.$bridge.GlobalIPv6Address)
    Check-Lab ($addresses[0] -match '\.' -and $addresses[1] -match ':') 'Missing IPv4 or IPv6 on disposable network'
    foreach ($ip in $addresses) { $null=Invoke-Engine exec -u app $client python /app/inspect_lab.py control $ip }
    Phase 'Exact default application startup, self-check, tunnel and restart'
    $create=@('create','--name',$name,'--network',$bridge)+$limits+$guard+$settings+@('-v',"${volume}:/data",$base)
    $id=Get-LabId (Invoke-Engine @create)
    $null=Invoke-Engine start $id
    Wait-Healthy $id $base $port
    Guarded-State $id seed
    $null=Invoke-Engine restart $id
    Wait-Healthy $id $base $port
    Guarded-State $id verify
    Remove-Probe $id
    Phase 'First guarded deployment with a simulated unfiltered predecessor'
    $legacyCmd=@('create','--name',$name,'--network',$bridge)+$limits+$settings+@('--cap-drop','ALL','--user','10001','--entrypoint','python','-v',"${volume}:/data",$second,'server.py')
    $legacy=Get-LabId (Invoke-Engine @legacyCmd)
    $null=Invoke-Engine start $legacy
    Wait-Healthy $legacy $second $port $false
    Exercise-Rollback $legacy $second $false $base
    Switch-Test $legacy $second $false $base $false
    $id=Get-LabId $name
    Guarded-State $id verify
    Phase 'Guarded rollback and replacement'
    Exercise-Rollback $id $base $true $second
    Switch-Test $id $base $true $second $false
    $id=Get-LabId $name
    Guarded-State $id verify
    Remove-Probe $id
    Phase 'Concurrent MCP synthetic workload inside the real guard'
    $cmd=@('create','--name',$name,'--network','none')+$limits+$guard+$settings+@('-v',"${volume}:/data",$base,'python','-B','/app/lab.py','serve')
    $id=Get-LabId (Invoke-Engine @cmd)
    $diagnosticId=$id
    Add-File $id 'lab.py' 'lab.py'
    $null=Invoke-Engine start $id
    for ($n=0;$n -lt 25;$n++) {
        try { $null=Invoke-Client $id health; break } catch { if ($n -eq 24) { throw }; Start-Sleep -Seconds 1 }
    }
    Check-Lab ((Invoke-Engine exec -u app $id cat /data/child-verified) -ceq 'ok') 'Guarded child not verified'
    Show-Metrics $id
    $watch=[Diagnostics.Stopwatch]::StartNew()
    $result=@(Invoke-Client $id workload)
    foreach ($row in $result) { Log-Lab $row }
    Check-Lab (($result[-1] | ConvertFrom-Json).completed -eq 12) 'Incomplete workload'
    Log-Lab "workload_ms=$($watch.ElapsedMilliseconds)"
    Show-Metrics $id
    Remove-Probe $id
    Phase 'Public DNS TLS anonymous media and decode'
    $null=Invoke-Engine network create --driver bridge --label $owner $online
    $cmd=@('create','--network',$online)+$limits+$guard+@('--tmpfs','/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777',$base,'python','-Bu','-c','import probe;probe.public()')
    $id=Get-LabId (Invoke-Engine @cmd)
    $diagnosticId=$id
    Add-File $id 'source/tests/egress/probe.py' 'probe.py'
    $out=@(Run-Probe $id 0)
    foreach ($row in $out) { Log-Lab (Safe-Line $row) }
    Check-Lab ($out -match '^PUBLIC_OK bytes') 'No public download evidence'
    Remove-Probe $id
} catch {
    Write-Failure $_ $diagnosticId $phase
    Log-Lab "FAILED $phase"
    throw
} finally {
    if ($null -ne $beforeServices) {
        try { Clear-Lab } catch { Write-Failure $_ $null cleanup; $cleanupProblems+='owned resources' }
        try {
            if (@(Invoke-Engine network ls --filter "label=$owner" --format '{{.Name}}') -ccontains $online) {
                $null=Invoke-Engine network rm $online
            }
            foreach ($k in 'network','volume') {
                if (@(Invoke-Engine $k ls -q --filter "label=$owner").Count) { $cleanupProblems+=$k }
            }
            if (@(Invoke-Engine ps -aq --filter "label=$owner").Count) { $cleanupProblems+='containers' }
            if (@(Invoke-Engine image ls -q --filter "label=$owner").Count) { $cleanupProblems+='images' }
        } catch { $cleanupProblems+='cleanup verification' }
        try {
            if (Compare-Object $beforeServices @(Snapshot)) { $cleanupProblems+='service drift' }
            elseif ($EmptyDesktop) { Log-Lab 'Empty engine confirmed' }
            else { Log-Lab 'Six service IDs, images, states, start times, restart counts and memberships unchanged' }
        } catch { $cleanupProblems+='service comparison' }
    }
    try { Remove-Item -LiteralPath $work -Recurse -Force } catch { $cleanupProblems+='temporary build context' }
    if ($cleanupProblems.Count) { Log-Lab "REVIEW $cleanupProblems"; throw 'Review cleanup and service evidence' }
    if ($null -ne $beforeServices) { Log-Lab 'Disposable cleanup verified. Docker build cache retained.' }
}
if ($needsReview) { Log-Lab 'REVIEW REQUIRED. Check routes or unavailable metrics.'; exit 2 }
Log-Lab 'PASS integrated lab only. No deployment authorised.'
