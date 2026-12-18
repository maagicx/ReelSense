# Windows PowerShell 5.1 integration checks. No external commands or real environment files.
$ErrorActionPreference = 'Stop'
$root = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory $root
Copy-Item (Join-Path $PSScriptRoot '..\release.ps1') $root
Push-Location $root
try {
    . .\release.ps1
    function Assert-True($condition, $label) { if (!$condition) { throw "Failed: $label" } }
    function Start-Sleep {}
    function curl.exe {
        if ($script:failHttp -and !($script:calls -contains 'start old')) {
            $global:LASTEXITCODE = 22
            return
        }
        $global:LASTEXITCODE = 0
        'ok'
    }
    $good = 'sha256:' + ('1' * 64)
    $next = 'sha256:' + ('2' * 64)
    function docker {
        $global:LASTEXITCODE = 0
        $cmd = $args -join ' '
        $script:calls += $cmd
        if ($cmd -match $script:failure) { $global:LASTEXITCODE = 1; return }
        switch -Regex ($cmd) {
            '^info ' { 'linux' }
            '^ps ' { if (!$Auth) { 'reelsense-server' } }
            '^container inspect .*\.Id' { 'old' }
            '^container inspect .*Running.* new$' {
                if ($script:unhealthy) { "${good}:true" } else { "${next}:true" }
            }
            '^container inspect .*Image.*Running.* old$' { "${good}:true"; return }
            '^container inspect .*\.Image.* old$' { $good }
            '^container inspect .*Running.* old$' { 'true' }
            '^container inspect .*Mounts' { '[{"Destination":"/data","Name":"transcribe-mcp-data"}]' }
            '^container inspect .*\.Name' { '/backup' }
            '^image inspect' {
                if ($cmd -match 'recovery-|sha256:1|reelsense-server$') { $good } else { $next }
            }
            '^network ls' { 'reelsense' }
            '^run .*--version$' {
                if ($script:downgrade -and $cmd -match 'sha256:1') { '2026.12.1.12345' }
                else { '2026.11.4.232659' }
                return
            }
            '^run ' { 'Image commit=unknown concurrency=2 download_MiB=512 frame_MiB=256'; 'yt-dlp[default,curl-cffi]==2026.1.1' }
            '^create ' { 'new' }
        }
    }
    function Exercise($operation, $fail, $badHealth, $staging) {
        $Mode = $operation
        $Auth = $staging
        $script:calls = @()
        $script:failure = $fail
        $script:unhealthy = $badHealth
        $rejected = $false
        try { $script:messages = (Start-Release 6>&1 | Out-String) }
        catch {
            $rejected = $true
            if (!$fail -or $fail -eq 'never' -and !$badHealth) { throw }
        }
        Assert-True ($rejected -eq ($fail -ne 'never' -or $badHealth)) $operation
    }
    foreach ($invalid in 'RS_MEMORY=', 'RS_MEMORY=2g', 'RS_PIDS=0','RS_CPUS=0',
             'RS_CPUS=-1','RS_LOG_SIZE=secret&echo','RS_SCRATCH=1.2g','RS_LOG_FILES=xx',
             'RS_OTHER=5',"RS_MEMORY=8g`nRS_MEMORY=9g") {
        Set-Content .env $invalid -Encoding ASCII
        $failed = $false
        try { $null = Get-Limits '.env' } catch {
            $failed = $true
            Assert-True ($_.Exception.Message -notmatch 'secret') 'redaction'
        }
        Assert-True $failed 'invalid resource accepted'
    }
    Set-Content .env 'RS_CPUS=1.5' -Encoding ASCII
    Set-Content .env.auth @('RS_PIDS=128','DEPLOYMENT_ENV=staging','AUTH_CLIENT_SECRET=SECRET_MARKER') -Encoding ASCII
    Set-Content cookies.txt 'synthetic' -Encoding ASCII
    foreach ($failure in '^info ', '^image inspect ', '^run ', '^create ') {
        Exercise Deploy $failure $false $false
        Assert-True (!($calls -match '^(stop|rm|rename) ')) 'service touched on preflight failure'
    }
    $script:downgrade = $true
    Exercise Deploy mismatch $false $false
    Assert-True (!($calls -match '^stop ')) 'silent downgrade'
    $script:downgrade = $false
    Exercise Deploy never $true $false
    Assert-True ($calls -contains 'start old') 'health rollback'
    Assert-True ($calls -contains "tag $good reelsense-server") 'actual image rollback'
    $script:failHttp = $true
    Exercise Deploy httpFailure $false $false
    Assert-True ($calls -contains 'start old') 'HTTP failure rollback'
    $script:failHttp = $false
    Exercise Deploy '^exec ' $false $false
    Assert-True ($calls -contains 'start old') 'deploy smoke rollback'
    Assert-True ($calls -match 'COOKIE_OWNER_ID= new sh /app/smoke.sh') 'anonymous public smoke'
    Add-Content .env 'DEPLOY_SMOKE=0' -Encoding ASCII
    Exercise Deploy never $false $false
    Assert-True (!($calls -match '^exec ')) 'optional smoke disabled'
    Exercise Update '^exec ' $false $false
    Assert-True ($calls -contains 'start old') 'smoke rollback'
    Assert-True (!(Test-Path extractor.approved.lock)) 'premature promotion'
    Exercise Update never $false $false
    Assert-True ($calls -match 'cookies.txt:/cookies') 'production cookie'
    Assert-True (Test-Path extractor.approved.lock) 'missing promotion'
    $promoted = Get-Content extractor.approved.lock -Raw
    Exercise Update '^exec ' $false $false
    Assert-True ((Get-Content extractor.approved.lock -Raw) -eq $promoted) 'failed update replaced previous pins'
    Exercise Update never $false $false
    Assert-True ((Get-Content extractor.approved.lock.previous -Raw) -eq $promoted) 'pin backup'
    Exercise Update never $false $false
    Exercise Run never $false $true
    foreach ($expected in ((Join-Path $root '.env.auth'),'Environment=staging','container=reelsense-server-auth',
                            'target=reelsense-server:auth','host_port=8011','branch=unknown','commit=unknown',
                            '--pids-limit 128','frame_MiB=256')) {
        Assert-True ($messages.Contains($expected)) "missing $expected"
    }
    Assert-True (!$messages.Contains('SECRET_MARKER')) 'settings redaction'
    Assert-True ($calls -match 'DEPLOYMENT_ENV=staging') 'environment forwarded'
    Assert-True (!($calls -match '^exec ')) 'configuration only'
    Assert-True (!($calls -match 'cookies.txt:/cookies')) 'production cookie leaked'
    Assert-True ($calls -match 'COOKIES_FILE= ') 'anonymous staging'
    $null = New-Item -ItemType Directory .git
    function git {
        $global:LASTEXITCODE = 0
        if ($args[0] -eq 'rev-parse') { 'a' * 40 } else { 'release/1-security-hardening' }
    }
    Exercise Deploy never $false $true
    Assert-True ($messages.Contains('branch=release/1-security-hardening')) 'checkout identification'
    Assert-True ($calls -match '^build .*--build-arg GIT_SHA=a{40} ') 'build revision'
    Assert-True ($calls -match '^exec .*COOKIE_OWNER_ID= ') 'anonymous staging deployment smoke'
    Set-Content cookies.auth.txt 'synthetic' -Encoding ASCII
    Exercise Run never $false $true
    Assert-True ($calls -match 'cookies.auth.txt:/cookies') 'staging cookie'
    Set-Content .env.auth 'DEPLOYMENT_ENV=production' -Encoding ASCII
    Exercise Run invalid $false $true
    Assert-True (!$calls) 'environment mismatch'
    Set-Content .env.auth 'DEPLOY_SMOKE=2' -Encoding ASCII
    Exercise Run invalid $false $true
    Assert-True (!$calls) 'invalid smoke flag'
    Write-Host 'Offline Windows checks passed.'
} finally {
    Pop-Location
    Remove-Item -LiteralPath $root -Recurse -Force
}
