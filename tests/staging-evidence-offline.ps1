# Local synthetic checks. This function shadows the Docker CLI.
$ErrorActionPreference = 'Stop'
function docker {
    $cmd = $args -join ' '
    $calls.Add($cmd)
    $global:LASTEXITCODE = 0
    switch -Regex ($cmd) {
        '^container inspect .*\.Id' { '1'*64 }
        '^container inspect .*\.Image' { 'sha256:' + ('2'*64) }
        '^container inspect .*\.Created' { '2026-12-18T18:00:00Z' }
        '^container inspect .*\.Mounts' { '[{"Type":"volume","Name":"' + $volumeName + '","Destination":"/data"}]' }
        '^container inspect .*HostConfig' { 'safe limits' }
        '^exec -i ' { $null = @($input); '604800' }
        '^run ' { $null = @($input); '{}' }
        '^stats |^exec --user ' { 'fixture' }
        default { throw 'Unexpected command' }
    }
}
$volumeName = 'transcribe-mcp-auth-data'
foreach ($seconds in @(0,604800)) {
    $calls = New-Object "System.Collections.Generic.List[string]"
    $null = & "$PSScriptRoot\staging-evidence.ps1" -HistoricalTtlSeconds $seconds
    $run = @($calls -match '^run ')
    if ($run.Count -ne 1 -or $run[0] -notmatch '--pull=never --network none --read-only .*src=transcribe-mcp-auth-data,dst=/data,readonly,volume-nocopy --entrypoint python' -or
        [bool]($run[0] -match '--ttl 604800') -ne [bool]$seconds -or $calls -match 'transcribe_video|--env-file|^restart |^deploy ') { throw "Unsafe command" }
}
foreach ($case in 'ttl','volume') {
    $calls = New-Object "System.Collections.Generic.List[string]"
    if ($case -eq 'volume') { $volumeName = 'other' }
    $failed = $false
    try { $null = & "$PSScriptRoot\staging-evidence.ps1" -HistoricalTtlSeconds 123 }
    catch { $failed = $true }
    if (!$failed -or ($calls -match '^run ')) { throw 'Preflight failed open' }
}
Write-Host 'Offline staging evidence checks passed.'
