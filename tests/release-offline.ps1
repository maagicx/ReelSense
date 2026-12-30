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
    $originalNet = 'reelsense'
    $tunnelNets = @('reelsense','other-apps')
    function docker {
        $global:LASTEXITCODE = 0
        $cmd = $args -join ' '
        $script:calls += $cmd
        if ($cmd -match $script:failure) { $global:LASTEXITCODE = 1; return }
        switch -Regex ($cmd) {
            '^info ' { 'linux' }
            '^ps ' {
                if (!$Auth) { 'reelsense-server' }
                if ($withTunnel) { 'reelsense-tunnel'; 'reelsense-server-auth' }
            }
            '^container inspect .*NetworkSettings' {
                $attached = switch -Regex ($cmd) {
                    ' (new|reelsense-tunnel)$' {
                        if ($Mode -eq 'Tunnel') { $replacementNets }
                        elseif ($cmd -match ' new$') { $createdNet }
                        else { $tunnelNets }
                    }
                    ' reelsense-server-auth$' { 'reelsense-staging' }
                    ' reelsense-server$' { 'reelsense-prod' }
                    ' old$' { if ($Mode -eq 'Tunnel') { $tunnelNets } else { $originalNet } }
                }
                $map = @{}
                foreach ($net in $attached) { $map[$net] = @{} }
                ConvertTo-Json -InputObject $map -Compress
            }
            '^container inspect .*Labels' { '{}' }
            '^container inspect .*Running.* reelsense-tunnel$' { 'true' }
            '^logs ' { 'Registered tunnel connection' }
            '^container inspect .*\.Id' { 'old' }
            '^container inspect .*Running.* new$' {
                if ($Mode -eq 'Tunnel') { 'true' }
                elseif ($Mode -in @('Migrate','RestoreShared')) { "${good}:true" }
                elseif ($script:unhealthy) { "${good}:true" } else { "${next}:true" }
            }
            '^container inspect .*Image.*Running.* old$' { "${good}:true"; return }
            '^container inspect .*\.Image.* old$' { $good }
            '^container inspect .*Running.* old$' { 'true' }
            '^container inspect .*Mounts' {
                if ($Auth) { '[{"Destination":"/data","Name":"transcribe-mcp-auth-data"}]' }
                else { '[{"Destination":"/data","Name":"transcribe-mcp-data"}]' }
            }
            '^container inspect .*\.Name' { '/backup' }
            '^image inspect .*Config.Labels' {
                if (($legacyOld -and $args[-1] -eq $good) -or ($legacyNew -and $args[-1] -eq $next)) { '{}' }
                else { '{"reelsense.egress":"v1"}' }
                return
            }
            '^(exec|run) .*egress_guard.py check$' {
                if ($badProof -and $cmd -match '^run ') { 'wrong' } else { 'reelsense-egress-v1' }
                return
            }
            '^image inspect' {
                if ($cmd -match 'recovery-|sha256:1|reelsense-server$') { $good } else { $next }
            }
            '^network ls' { 'reelsense'; 'reelsense-prod' }
            '^network inspect .*Driver' {
                if ($wrongDriver) { "$($args[-1]):overlay:false" } else { "$($args[-1]):bridge:false" }
            }
            '^network inspect .*Containers' {
                if ($foreignPeer) { '{"other":{"Name":"other"}}' }
                elseif ($tunnelNets -contains $args[-1]) { '{"abc":{"Name":"reelsense-tunnel"}}' }
                else { '{}' }
            }
            '^network connect ' { $script:tunnelNets += $args[-2] }
            '^run .*--version$' {
                if ($script:downgrade -and $cmd -match 'sha256:1') { '2026.12.1.12345' }
                else { '2026.11.4.232659' }
                return
            }
            '^run ' { 'Image commit=unknown concurrency=2 download_MiB=512 frame_MiB=256'; if ($policyProof) { 'Cookie policy verified SEC-02A' }; 'yt-dlp[default,curl-cffi]==2026.1.1' }
            '^create ' {
                $script:createdNet = $args[([array]::IndexOf($args,'--network') + 1)]
                'new'
            }
        }
    }
    function Exercise($operation, $fail, $badHealth, $staging) {
        $Mode = $operation
        $Auth = $staging
        $script:calls = @()
        $script:failure = $fail
        $script:unhealthy = $badHealth
        $rejected = $false
        try { $script:messages = (Start-Release 6>&1 | Out-String -Width 4096) }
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
    foreach ($failure in '^exec -u app old .*egress_guard.py check$', '^run .*egress_guard.py check$', 'badProof', 'legacyNew', 'legacyOld') {
        $badProof = $failure -eq 'badProof'
        $legacyNew = $failure -eq 'legacyNew'
        $legacyOld = $failure -eq 'legacyOld'
        Exercise Deploy $failure $false $false
        Assert-True (!($calls -match '^(stop|create|rm|rename) ')) 'egress refusal after disruption'
    }
    $AllowLegacyRollback = $true
    Exercise Deploy '^exec -u app new .*egress_guard.py check' $false $false
    Assert-True (($calls -contains 'start old') -and !($calls -match '^exec -u app old ')) 'first rollback'
    $legacyOld = $false
    $AllowLegacyRollback = $false
    Exercise Deploy '^exec -u app new .*egress_guard.py check' $false $false
    Assert-True (@($calls -match '^exec -u app old .*egress_guard.py check').Count -eq 2) 'rollback egress verification'
    Assert-True ($calls -match '^create .*--cap-drop ALL .*--cap-add NET_ADMIN ') 'missing runtime policy'
    Assert-True (!($calls -match '^create .*--init')) 'privileged reaper'
    Assert-True (!($calls -match '^run .* -v .*egress_guard.py check')) 'mounted guard probe'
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
    Exercise Deploy '^exec .*smoke.sh' $false $false
    Assert-True ($calls -contains 'start old') 'deploy smoke rollback'
    Assert-True ($calls -match 'COOKIE_OWNER_ID= new sh /app/smoke.sh') 'anonymous public smoke'
    Add-Content .env 'DEPLOY_SMOKE=0' -Encoding ASCII
    Exercise Deploy never $false $false
    Assert-True (!($calls -match '^exec .*smoke.sh')) 'optional smoke disabled'
    Exercise Update '^exec .*smoke.sh' $false $false
    Assert-True ($calls -contains 'start old') 'smoke rollback'
    Assert-True ($calls -match 'COOKIES_FILE= -e COOKIE_SHARED=0 -e COOKIE_OWNER_ID= new sh /app/smoke.sh') 'anonymous update'
    Assert-True (!(Test-Path extractor.approved.lock)) 'premature promotion'
    Exercise Update never $false $false
    Assert-True ($calls -match 'cookies.txt:/cookies') 'production cookie'
    Assert-True (Test-Path extractor.approved.lock) 'missing promotion'
    $promoted = Get-Content extractor.approved.lock -Raw
    $policyProof = $true
    Add-Content .env 'COOKIE_SHARED=1' -Encoding ASCII
    $beforePolicy = Get-Content .env -Raw
    Exercise Update '^exec .*smoke.sh' $false $false
    Assert-True ($calls -contains 'start old') 'policy rollback did not restore guarded predecessor'
    Assert-True ((Get-Content .env -Raw) -ceq $beforePolicy) 'rollback changed cookie policy'
    Assert-True ((Get-Content extractor.approved.lock -Raw) -eq $promoted) 'failed update replaced previous pins'
    Exercise Update never $false $false
    Assert-True ((Get-Content extractor.approved.lock.previous -Raw) -eq $promoted) 'pin backup'
    Exercise Update never $false $false
    Set-Content .env 'RS_CPUS=1.5' -Encoding ASCII
    $policyProof = $false
    Exercise Run never $false $true
    foreach ($expected in ((Join-Path $root '.env.auth'),'Environment=staging','container=reelsense-server-auth',
                            'target=reelsense-server:auth','host_port=8011','branch=unknown','commit=unknown',
                            '--pids-limit 128','frame_MiB=256')) {
        Assert-True ($messages.Contains($expected)) "missing $expected"
    }
    Assert-True (!$messages.Contains('SECRET_MARKER')) 'settings redaction'
    Assert-True ($calls -match 'DEPLOYMENT_ENV=staging') 'environment forwarded'
    Assert-True (!($calls -match '^exec .*smoke.sh')) 'configuration only'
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
    Add-Content .env.auth 'COOKIE_SHARED=1' -Encoding ASCII
    Exercise Run missingPolicy $false $true
    Assert-True (!($calls -match '^(stop|rm|rename|create) ')) 'older image must not bypass policy'
    $policyProof = $true
    Exercise Deploy '/app/preflight.py' $false $true
    Assert-True (!($calls -match '^(stop|rm|rename|create) ')) 'invalid policy disturbed predecessor'
    Exercise Run never $false $true
    Assert-True (!$messages.Contains('11111111-')) 'policy identity disclosure'
    Add-Content .env.auth 'COOKIE_OWNER_ID=entra:fixture' -Encoding ASCII
    Exercise Run conflict $false $true
    Assert-True (!$calls) 'conflict reached Docker'
    $policyProof = $false
    foreach ($bad in 'COOKIE_SHARED=true','COOKIE_SHARED=',"COOKIE_SHARED=0`nCOOKIE_SHARED=1") {
        Set-Content .env.auth $bad -Encoding ASCII
        Exercise Run invalid $false $true
        Assert-True (!$calls) 'invalid shared mode reached Docker'
    }
    Set-Content .env.auth 'DEPLOYMENT_ENV=production' -Encoding ASCII
    Exercise Run invalid $false $true
    Assert-True (!$calls) 'environment mismatch'
    Set-Content .env.auth 'DEPLOY_SMOKE=2' -Encoding ASCII
    Exercise Run invalid $false $true
    Assert-True (!$calls) 'invalid smoke flag'
    foreach ($invalid in 'reelsense','bridge','host','reelsense-prod','reelsense-staging;echo','',
             "reelsense-staging`nREELSENSE_NETWORK=reelsense-staging") {
        Set-Content .env.auth "REELSENSE_NETWORK=$invalid" -Encoding ASCII
        Exercise Run invalid $false $true
        Assert-True (!$calls) 'network setting accepted'
    }
    Set-Content .env.auth 'REELSENSE_NETWORK=reelsense-staging-lab' -Encoding ASCII
    Exercise Run never $false $true
    Assert-True ($createdNet -eq 'reelsense-staging-lab') 'custom bridge'
    Set-Content .env.auth 'REELSENSE_NETWORK=reelsense-staging' -Encoding ASCII
    $withTunnel = $true
    Exercise Run migrationRequired $false $true
    Assert-True (!($calls -match '^(stop|create|network connect) ')) 'implicit migration'
    $originalNet = @('reelsense','reelsense-staging')
    Exercise Migrate multiple $false $true
    Assert-True (!($calls -match '^stop ')) 'dual-homed app accepted'
    $originalNet = 'reelsense'
    $wrongDriver = $true
    Exercise Migrate driver $false $true
    Assert-True (!($calls -match '^(stop|create|network connect) ')) 'unsupported driver'
    $wrongDriver = $false
    $foreignPeer = $true
    Exercise Migrate occupied $false $true
    Assert-True (!($calls -match '^(stop|create|network connect) ')) 'foreign peer accepted'
    $foreignPeer = $false
    Exercise Migrate '^network connect ' $false $true
    Assert-True (!($calls -match '^stop ')) 'tunnel failure stopped old app'
    Exercise Migrate never $false $true
    Assert-True ($calls -contains 'network connect --gw-priority=-1 reelsense-staging reelsense-tunnel') 'attach staging'
    Assert-True ($calls -match "^create .*--network reelsense-staging .*transcribe-mcp-auth-data:/data .*$good$") 'image and data'
    Assert-True (!($calls -match '^(build|network disconnect|.*reelsense-prod) ')) 'unexpected changes'
    Assert-True ($calls -match '^run --rm --network container:reelsense-tunnel .*reelsense-server-auth') 'origin route'
    Exercise Migrate '^run --rm --network container:' $false $true
    Assert-True ($calls -contains 'start old') 'origin route failure did not restore app'
    $originalNet = 'reelsense-staging'
    Exercise Migrate never $false $true
    Assert-True (!($calls -match '^(tag|create|stop|network connect) ')) 'repeat migration'
    Set-Content .env.auth 'DEPLOYMENT_ENV=staging' -Encoding ASCII
    foreach ($operation in 'Run','Deploy') {
        Exercise $operation never $false $true
        Assert-True ($createdNet -eq 'reelsense-staging') 'shared network regression'
    }
    Exercise RestoreShared never $false $true
    Assert-True ($createdNet -eq 'reelsense') 'explicit rollback'
    $originalNet = 'reelsense'
    Exercise RestoreShared never $false $true
    Assert-True (!($calls -match '^stop ')) 'repeat rollback'
    Exercise Update never $false $false
    Assert-True ($createdNet -eq 'reelsense') 'production silently migrated'
    Add-Content .env 'REELSENSE_NETWORK=reelsense-prod' -Encoding ASCII
    Exercise Migrate missingTarget $false $false
    Assert-True (!$calls) 'implicit production target'
    $Production = $true
    Exercise Migrate twoTargets $false $true
    Assert-True (!$calls) 'ambiguous migration target'
    Exercise Migrate '^start new' $false $false
    Assert-True ($calls -contains 'start old') 'production migration recovery'
    Exercise Migrate never $false $false
    Assert-True ($createdNet -eq 'reelsense-prod') 'production migration'
    $Production = $false
    $originalNet = 'reelsense-prod'
    $tunnelNets = @('reelsense','other-apps','reelsense-staging')
    Exercise Update absent $false $false
    Assert-True (!($calls -match '^(stop|network connect) ')) 'silent repair on update'
    $tunnelNets += 'reelsense-prod'
    Exercise Update never $false $false
    Assert-True ($createdNet -eq 'reelsense-prod') 'update rejoined shared'
    Add-Content .env 'CLOUDFLARE_TUNNEL_TOKEN=TOKEN_MARKER' -Encoding ASCII
    $replacementNets = @('reelsense')
    Exercise Tunnel missing $false $false
    Assert-True (!($calls -match '^(rm -f|rename) old')) 'incomplete replacement retired tunnel'
    $replacementNets = @('reelsense','other-apps','reelsense-prod','reelsense-staging')
    Exercise Tunnel '^logs ' $false $false
    Assert-True (!($calls -match '^(rm -f|rename) old')) 'unregistered connector retired tunnel'
    Exercise Tunnel never $false $false
    foreach ($endpoint in 'name=reelsense,gw-priority=1','other-apps','reelsense-prod','reelsense-staging') {
        Assert-True ($calls -match "--network $endpoint ") 'missing tunnel endpoint'
    }
    Assert-True (!($calls -match 'TOKEN_MARKER') -and !$messages.Contains('TOKEN_MARKER')) 'token exposure'
    Assert-True ($calls -contains 'rm -f old') 'old connector not retired'
    Write-Host 'Offline Windows checks passed.'
} finally {
    Pop-Location
    Remove-Item -LiteralPath $root -Recurse -Force
}
