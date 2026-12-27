# No engine is contacted. Run the mock from a temporary copy beside the packaged script.
$ErrorActionPreference='Stop'
function Get-NetRoute { [pscustomobject]@{DestinationPrefix='10.0.0.0/8'} }
function docker.exe {
    $global:LASTEXITCODE=0
    $a=@($args)
    if ($a[0] -eq '--context') { $a=$a[2..($a.Count-1)] }
    $cmd=$a -join ' '
    $m.calls.Add($cmd)
    $last=$a[-1]
    switch -Regex ($cmd) {
        '^context inspect' { 'npipe:////./pipe/dockerDesktopLinuxEngine'; return }
        '^info .*OSType' { 'linux';return }
        '^info .*Cgroup' { '1';return }
        '^version ' { '29.10.2';return }
        '^container inspect .*StartedAt' { ('a'*64)+' sha256:'+('1'*64)+' running start 0 {}';return }
        '^build ' {
            $m.i++
            $m.images[$a[-2]]='sha256:'+("$($m.i)"*64)
            $m.fingerprint=($cmd -split 'reelsense.snapshot=')[1].Split(' ')[0]
            return
        }
        '^image inspect .*Labels' { @{'reelsense.snapshot'=$m.fingerprint;'reelsense.lab'=$name;'reelsense.egress'='v1'} | ConvertTo-Json -Compress;return }
        '^image inspect ' { $m.images[$last]; return }
        '^image ls --filter reference=' { 'tag';return }
        '^image rm ' { $m.images.Remove($last);return }
        '^image ls ' { $m.images.Keys;return }
        '^run .*build-info.json' { '{"git_commit":null,"build_date_utc":"now"}';return }
        '^run .*meminfo' { 'MemAvailable: 9000000 kB';'test';return }
        '^run .*UNSAFE_READY' { $global:LASTEXITCODE=1;Write-Error 'ReelSense egress startup or verification failed';return }
        '^run .*egress_guard.py check' { 'reelsense-egress-v1';return }
        '^create ' {
            $m.n++
            $key=$m.n.ToString('x64')
            $m.ids[$key]=$cmd
            if ($cmd -match '--name ([^ ]+)') { $m.names[$Matches[1]]=$key }
            $key
            return
        }
        '^container inspect .*\.Id' { if ($m.names[$last]) { $m.names[$last] } else { $last };return }
        '^container inspect .*Labels' { @{'reelsense.lab'=$name} | ConvertTo-Json -Compress;return }
        '^container inspect .*NetworkSettings' { @{$bridge=@{IPAddress='172.20.0.3';GlobalIPv6Address='fd00::3'}} | ConvertTo-Json -Compress;return }
        '^container inspect .*Mounts' { '[{"Destination":"/data","Name":"'+$volume+'"}]';return }
        '^container inspect .*\.Name' { '/old';return }
        '^container inspect .*OOMKilled' { 'false:0';return }
        '^container inspect .*\.Image' {
            if ($m.ids[$last] -match 'sha256:[a-f0-9]{64}') {
                $state=$Matches[0]
                if ($cmd -match 'Running') { $state+=':true' }
                $state
            }
            return
        }
        '^wait ' { if ($m.ids[$last] -match 'UNSAFE_READY') { '1' } else { '0' };return }
        '^logs ' {
            if ($m.ids[$last] -match 'UNSAFE_READY') { 'INJECT_VERIFY';'ReelSense egress startup or verification failed' }
            elseif ($m.ids[$last] -match 'routes') { '{"total":1,"review":[]}' }
            elseif ($m.ids[$last] -match 'probe.public') { 'PUBLIC_OK bytes 195770' }
            else { 'SINK_READY';'CONTROL';'CONTROL' }
            return
        }
        '^exec .*healthz' { 'healthy';return }
        '^exec .*inspect_lab.py health' { 'HEALTH_OK';return }
        '^exec .*egress_guard.py check' { 'reelsense-egress-v1';return }
        '^exec .*inspect_lab.py process' { 'UID10001_STORAGE_PID1_APP_OK';return }
        '^exec .*nft -j' { $m.counter++;'{"nftables":[{"counter":{"name":"denied","packets":'+$m.counter+'}}]}';return }
        '^exec .*storage-proof' { $name;return }
        '^exec .*child-verified' { 'ok';return }
        '^exec .*metrics' { '{"review":[]}';return }
        '^exec .*workload' {
            if ($m.broken) { $global:LASTEXITCODE=19;Write-Error 'fixture failure';return }
            '{"completed":12}';return
        }
        '^exec ' { return }
        '^tag ' { $m.images[$last]=$a[1];return }
        '^rename ' { $m.names[$last]=$a[1];return }
        '^ps ' { $m.ids.Keys;return }
        '^rm ' { $m.ids.Remove($last);return }
        '^(network|volume) create ' { $m.resources[$last]=$a[0];return }
        '^(network|volume) ls ' { foreach ($k in $m.resources.Keys) { if ($m.resources[$k] -eq $a[0]) { $k } };return }
        '^(network|volume) rm ' { $m.resources.Remove($last);return }
        '^(port|start|stop|cp|restart) ' { return }
        default { throw "Unknown mock command $($a[0])" }
    }
}
foreach ($broken in $false,$true) {
    $m=@{calls=(New-Object 'System.Collections.Generic.List[string]');images=@{};i=0;n=0;counter=0;ids=@{};names=@{};resources=@{};broken=$broken}
    try {
        & "$PSScriptRoot\ReelSense-Integrated.ps1"
        if ($broken) { throw 'missed failure' }
    } catch {
        if (!$broken -or $_.Exception.Message -notmatch 'workload failed .exit 19') { throw }
    }
    if ($m.ids.Count -or $m.images.Count -or $m.resources.Count -or
        @($m.calls -match '^stop ').Count -ne 4 -or
        ($m.calls -match 'prune|--privileged|--network host|--publish|--env-file|docker.sock|^(stop|rm|restart|rename|exec) .*reelsense-server')) { throw 'Lifecycle error' }
}
Write-Host 'Integrated mock passed'
