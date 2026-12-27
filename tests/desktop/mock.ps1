# Execute both transfer artifacts with no daemon. Do not invoke Docker here.
$ErrorActionPreference='Stop'
$global:LASTEXITCODE=0
function Start-Sleep {}
function docker.exe {
    $global:LASTEXITCODE=0
    $cmd = ($args -join ' ') -replace '^--context desktop-linux ', ''
    $mockLab.calls.Add($cmd)
    $last = $args[-1]
    $baseId = 'sha256:' + ('a'*64)
    $newId = 'sha256:' + ('b'*64)
    $origId = '1'*64
    $testId = '2'*64
    $seedId = '3'*64
    switch -Regex ($cmd) {
        '^context inspect ' { 'npipe:////./pipe/dockerDesktopLinuxEngine'; return }
        '^info ' { 'linux'; return }
        '^container inspect .* reelsense-server-auth$' { if ($caseName -eq 'Rollback') { 'sha256:' + ('c'*64) } else { $baseId }; return }
        '^run .*build-info.json' { '{"git_commit":"05bada55ccbf424eb263afb6ba732df09c9f8d63"}'; return }
        '^run .*/proc/meminfo' { "MemAvailable:  $($mockLab.free) kB"; return }
        '^run .*preflight' {
            if ($cmd -match 'PORT=9999') { Write-Error 'ValueError: Internal port must be 8010'; $global:LASTEXITCODE=1;return }
            'Image commit=fixture concurrency=2 download_MiB=512 frame_MiB=256'
            'yt-dlp==1'
            return
        }
        '^network create|^volume create|^cp |^start |^stop |^image rm |^volume rm|^network rm' { return }
        '^create ' {
            if ($cmd -match '-seed ') { $seedId; return }
            if ($cmd -match 'LAB_FAULT=([a-z]+)') {
                $mockLab.fault=$Matches[1]
                $testId
            } else {
                $mockLab.active=$origId
                $origId
            }
            return
        }
        '^container inspect .*\.Id' { if ($last -match '^rs-check-') { $mockLab.active } else { $last }; return }
        '^container inspect .*Labels' { '{"reelsense.lab":"' + $name + '"}'; return }
        '^container inspect .*Status' { 'status=running exit=0 oom=false restarts=0'; return }
        '^logs ' { 'lab-server-tail'; Write-Error 'AUTH_CLIENT_SECRET=mock-sensitive'; return }
        '^container inspect .*Running' { if ($last -eq $origId) { "${baseId}:true" } else { "${newId}:true" }; return }
        '^container inspect .*Image' { $baseId; return }
        '^container inspect .*StartedAt' { 'fixed'; return }
        '^container inspect .*Networks' { '{"' + $bridge + '":{}}'; return }
        '^container inspect .*Mounts' { '[{"Name":"' + $volume + '","Destination":"/data"}]'; return }
        '^container inspect .*OOMKilled' { 'false:0'; return }
        '^container inspect .*Name' { '/backup'; return }
        '^port ' { return }
        '^container commit' {
            if ($last -match ':original$') { $mockLab.images[$last]=$baseId; $baseId }
            else { $mockLab.images[$last]=$newId; $newId }
            return
        }
        '^tag ' { $mockLab.images[$last]=$args[-2]; return }
        '^image inspect' { $mockLab.images[$last]; return }
        '^rename ' { if ($last -eq $name) { $mockLab.active=$args[-2] };return }
        '^exec ' {
            if ($caseName -eq 'BrokenMetrics' -and $last -eq 'metrics') {
                '{"pids.max":128}'
                Write-Error 'RuntimeError: pids.max expected=256 actual=128'
                $global:LASTEXITCODE=1
                return
            }
            if ($caseName -eq 'BrokenWorkload' -and $last -eq 'workload') {
                'phase=overlap source_mib=256'
                Write-Error 'Traceback (most recent call last):'
                Write-Error 'RuntimeError: fixture error'
                Write-Error 'Bearer mock-sensitive'
                $global:LASTEXITCODE=42
                return
            }
            if ($cmd.Contains($testId) -and $last -eq $mockLab.fault) {
                $mockLab.marker=$last
                Write-Error "injected $last failure"
                $global:LASTEXITCODE=1
            }
            if ($last -eq 'verify') { 'verified' }
            if ($last -eq 'marker') { if ($mockLab.fault -eq 'success') { 'success' } else { $mockLab.marker } }
            if ($last -eq 'metrics') {
                if ($caseName -eq 'Rollback') { '{"controllers":{"memory":"v2","cpu":"v2","pids":"v2"}}' }
                else { '{"controllers":{"memory":"v1","cpu":"v1","pids":"v1"}}' }
                if ($caseName -eq 'PartialMetrics') { '{"review":["pids.events.max"]}' }
                else { '{"review":[]}' }
            }
            if ($last -eq 'workload') { '{"fixture":true}' }
            return
        }
        '^ps ' { if ($mockLab.active) { $mockLab.active }; return }
        '^network ls' { $bridge; return }
        '^volume ls' { $volume; return }
        '^image ls' { 'test'; return }
        '^rm ' { return }
        default { throw "Unexpected operation $cmd" }
    }
}
foreach ($caseName in 'Workload','Rollback','LowMemory','BrokenWorkload','BrokenMetrics','PartialMetrics') {
    $mockLab = @{calls=(New-Object 'System.Collections.Generic.List[string]');images=@{};free=8000000}
    $file = if ($caseName -eq 'Rollback') { 'ReelSense-Rollback.ps1' } else { 'ReelSense-Workload.ps1' }
    if ($caseName -eq 'LowMemory') { $mockLab.free=1024 }
    try {
        & (Join-Path $PSScriptRoot $file)
        if (($caseName -eq 'PartialMetrics') -ne ($LASTEXITCODE -eq 2)) { throw 'wrong review status' }
        if ($caseName -eq 'LowMemory') { throw 'memory gate missing' }
    } catch {
        if ($caseName -eq 'BrokenMetrics') {
            if ($_.Exception.Message -notmatch 'exec metrics failed' -or !($mockLab.calls -match '^network rm rs-check-')) { throw }
            continue
        }
        if ($caseName -eq 'BrokenWorkload') {
            if ($_.Exception.Message -notmatch 'exec workload failed .exit 42') { throw }
            if (!($mockLab.calls -match '^volume rm rs-check-')) { throw 'cleanup missing after failure' }
            continue
        }
        if ($caseName -ne 'LowMemory' -or $_.Exception.Message -notlike 'Require at least*') { throw }
        if ($mockLab.calls -match '^create ') { throw 'cutover despite low memory' }
        continue
    }
    if ($mockLab.calls -match '^(stop|start|rm|rename|exec|tag|cp) .*reelsense-(server|tunnel)|--publish|--env-file|prune') { throw 'unsafe target' }
    if (!($mockLab.calls -match '^volume rm rs-check-') -or !($mockLab.calls -match '^network rm rs-check-')) { throw 'cleanup missing' }
    if ($caseName -eq 'Rollback' -and @($mockLab.calls -match '^stop ').Count -ne 3) { throw 'wrong cutover count' }
}
$reports = (Get-ChildItem -LiteralPath $PSScriptRoot -Filter '*-rs-check-*.txt' | Get-Content) -join "`n"
foreach ($term in 'Start diagnostics-v3','REVIEW REQUIRED','pids.events.max','exec workload failed (exit 42)','phase=overlap source_mib=256','Traceback',
                   'Workload/initial-metrics','pids.max expected=256 actual=128','RuntimeError: fixture error','lab-server-tail','status=running','cutover/health',
                   'cutover/smoke','injected smoke failure','injected health failure','Disposable Docker cleanup completed.') {
    if (!$reports.Contains($term)) { throw "Missing report diagnostic $term" }
}
if ($reports.Contains('mock-sensitive')) { throw 'Leaked data' }
Write-Host 'Mock harness passed'

# Windows PowerShell represents native stderr differently from Write-Error.
# Exercise the generated capture function with a harmless local cmd.exe instead.
$source = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'ReelSense-Workload.ps1')
$begin = $source.IndexOf('function Invoke-Engine {')
$end = $source.IndexOf('function Write-Failure(')
$native = $source.Substring($begin,$end-$begin).Replace('docker.exe --context desktop-linux','cmd.exe /d /c')
. ([scriptblock]::Create($native))
$cmdFile = Join-Path $PSScriptRoot 'streams.cmd'
@('@echo off','echo partial-progress','echo Traceback (most recent call last): 1>&2',
  'echo RuntimeError: native failure 1>&2','exit /b 37') | Set-Content -Encoding ASCII -LiteralPath $cmdFile
try {
    Push-Location $PSScriptRoot
    try { Invoke-Engine streams.cmd; throw 'Did not detect native exit' }
    catch {
        $detail = $_.Exception.Data
        if ($detail['exit'] -ne 37 -or $detail['stdout'] -notcontains 'partial-progress' -or
            ($detail['stderr'] -join ' ') -notmatch 'RuntimeError: native failure') { throw }
    }
} finally { Pop-Location; Remove-Item -LiteralPath $cmdFile }
Write-Host 'Native stderr and stdout capture passed'
