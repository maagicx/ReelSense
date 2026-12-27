# Runs the generated transfer script in a disposable folder. No real engine.
$ErrorActionPreference = 'Stop'
function docker.exe {
    $global:LASTEXITCODE = 0
    $cmd = ($args -join ' ') -replace '^--context desktop-linux ', ''
    $history.Add($cmd)
    switch -Regex ($cmd) {
        '^context inspect' { 'npipe:////./pipe/dockerDesktopLinuxEngine'; return }
        '^info ' { 'linux'; return }
        '^version ' { 'mock'; return }
        '^container inspect .*\.StartedAt' { ('a'*64) + ' sha256:' + ('b'*64) + ' running 1 0 {}'; return }
        '^(container inspect|image inspect .*\.Id)' { 'sha256:' + ('b'*64); return }
        '^image inspect' { '["reelsense-server:auth"]'; return }
        '^run .* /proc/meminfo' { 'MemTotal: 123 kB'; 'MemAvailable: 6000000 kB'; return }
        '^run .* --version' { 'nft fixture'; return }
        '^run .* fault$' { 'EXPECTED_REFUSAL'; $global:LASTEXITCODE=42; return }
        '^run .* offline$' {
            if ($broken) { 'nft fixture error'; $global:LASTEXITCODE=1; return }
            'privilege checks passed uid 10001'; 'OFFLINE_OK controls=18'; return
        }
        '^run .* online$' { 'privilege checks passed uid 10001'; 'PUBLIC_OK bytes 1'; return }
        '^network create ' { 'fixture-id'; return }
        '^image ls ' { 'fixture-tag'; return }
        '^(build |ps |image rm rs-egress-|network rm fixture-id)' { return }
        default { throw "Unexpected Docker operation $cmd" }
    }
}
foreach ($broken in $false,$true) {
    $history = New-Object 'System.Collections.Generic.List[string]'
    try {
        & (Join-Path $PSScriptRoot 'ReelSense-EgressPilot.ps1')
        if ($broken) { throw 'failure missed' }
    } catch {
        if (!$broken -or $_.Exception.Message -notmatch 'Exercise offline failed exit 1') { throw }
    }
    if ($history -match 'prune|--privileged|--network host|--publish|--env-file|--volume|docker.sock') { throw 'scope' }
    if (!($history -match '^image rm rs-egress-')) { throw 'missing cleanup' }
    if ($broken -and ($history -match 'online$|network create')) { throw 'continued after failure' }
    if (!$broken -and (@($history -match ' offline$').Count -ne 2 -or !($history -match 'network rm fixture-id'))) { throw 'recreation' }
}
Write-Host 'Pilot PowerShell mock passed'
