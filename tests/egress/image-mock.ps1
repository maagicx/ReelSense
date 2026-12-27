# Windows PowerShell 5.1. Shadows docker.exe for the complete image test.
$ErrorActionPreference = 'Stop'
function docker.exe {
    $global:LASTEXITCODE = 0
    $line = ($args -join ' ') -replace '^--context desktop-linux ', ''
    $testCase.history.Add($line)
    switch -Regex ($line) {
        '^context inspect' { 'npipe:////./pipe/dockerDesktopLinuxEngine'; return }
        '^run --rm' {
            $global:LASTEXITCODE = 1
            'ReelSense egress startup or verification failed'
            return
        }
        '^run -d ' { $testCase.starts=1; 'a'*64; return }
        '^container inspect' { 'running'; return }
        '^logs' { 1..$testCase.starts | ForEach-Object { 'Serving HTTP' }; return }
        '^exec .*egress_guard.py' { 'reelsense-egress-v1'; return }
        '^exec ' { return }
        '^restart ' { $testCase.starts++; return }
        '^(rm -f |ps -aq )' { return }
        default { throw "Unexpected operation $line" }
    }
}
$testCase = @{history=(New-Object 'System.Collections.Generic.List[string]'); starts=0}
& (Join-Path $PSScriptRoot 'image-offline.ps1') -ImageId ('sha256:' + ('b'*64))
if (@($testCase.history -match '^run .*--network none').Count -ne 4 -or
    @($testCase.history -match '^restart a{64}$').Count -ne 2 -or
    @($testCase.history -match '^rm -f a{64}$').Count -ne 2 -or
    @($testCase.history -match '^exec .*egress_guard.py').Count -ne 4 -or
    ($testCase.history -match 'reelsense-server|prune|--privileged|--publish|--env-file|--volume|docker.sock')) {
    throw 'Image check isolation or lifecycle regression'
}
Write-Host 'Image mock passed'
