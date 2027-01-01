# Shared Windows Docker Desktop cutover. Never interpolate .env lines into cmd.exe.
param([ValidateSet('Run','Update','Deploy','Migrate','RestoreShared','Tunnel')][string]$Mode = 'Run', [switch]$Auth,
      [switch]$Production, [switch]$AllowExtractorDowngrade, [switch]$AllowLegacyRollback)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Invoke-Engine {
    # Some Docker errors include raw env-file lines. Report only the operation.
    $ErrorActionPreference = 'Continue'
    $output = & docker @args 2>$null
    if ($LASTEXITCODE -ne 0) { throw "Docker $($args[0]) failed." }
    return $output
}

function Get-Limits($file) {
    $values = @{ RS_CPUS='4'; RS_MEMORY='6g'; RS_PIDS='256'; RS_SCRATCH='2g'
                 RS_LOG_SIZE='10m'; RS_LOG_FILES='3' }
    $seen = @{}
    foreach ($line in [IO.File]::ReadAllLines((Resolve-Path -LiteralPath $file).Path)) {
        if ($line -notmatch '^\s*RS_') { continue }
        if ($line -cnotmatch '^(RS_[A-Z_]+)=(.*)$') { throw 'Malformed RS_ setting.' }
        $key = $Matches[1]
        $value = $Matches[2]
        if (!$values.ContainsKey($key)) { throw 'Unsupported RS_ setting.' }
        if ($seen[$key]) { throw "Duplicate $key." }
        $seen[$key] = $true
        $pattern = switch ($key) {
            'RS_CPUS' { '^(0|[1-9][0-9]{0,3})(\.[0-9]{1,3})?$' }
            'RS_PIDS' { '^[1-9][0-9]{0,6}$' }
            'RS_LOG_FILES' { '^[1-9][0-9]{0,2}$' }
            default { '^[1-9][0-9]{0,6}[kmg]$' }
        }
        if ($value -cnotmatch $pattern) { throw "Invalid $key. Check .env.example." }
        $values[$key] = $value
    }
    if ([double]$values.RS_CPUS -lt 0.01) { throw 'RS_CPUS must be at least 0.01.' }
    $bytes = @{}
    foreach ($key in 'RS_MEMORY','RS_SCRATCH') {
        $size = $values[$key]
        $bytes[$key] = [long]$size.Substring(0,$size.Length-1) * @{k=1KB;m=1MB;g=1GB}[$size[-1].ToString()]
    }
    if ($bytes.RS_MEMORY -lt 6MB -or $bytes.RS_SCRATCH -ge $bytes.RS_MEMORY) {
        throw 'RS_MEMORY must be at least 6m and exceed RS_SCRATCH.'
    }
    @('--log-driver','json-file','--log-opt',"max-size=$($values.RS_LOG_SIZE)",
      '--log-opt',"max-file=$($values.RS_LOG_FILES)",'--cpus',$values.RS_CPUS,
      '--memory',$values.RS_MEMORY,'--pids-limit',$values.RS_PIDS,
      '--tmpfs',"/scratch:rw,nosuid,nodev,noexec,size=$($values.RS_SCRATCH),uid=10001,gid=10001,mode=0700")
}

function Get-LaunchOptions($path, $stage) {
    $environment = if ($stage) { 'staging' } else { 'production' }
    $smoke = '1'
    $cookiePolicy = $false
    $seen = @{}
    foreach ($line in [IO.File]::ReadAllLines($path)) {
        if ($line -notmatch '^\s*(DEPLOYMENT_ENV|DEPLOY_SMOKE|COOKIE_OWNER_ID|COOKIE_SHARED)\b') { continue }
        if ($line -cnotmatch '^(DEPLOYMENT_ENV|DEPLOY_SMOKE|COOKIE_OWNER_ID|COOKIE_SHARED)=(.*)$') { throw 'Malformed deployment option.' }
        $key = $Matches[1]
        $value = $Matches[2]
        if ($seen[$key]) { throw "Duplicate $key." }
        $seen[$key] = $true
        if ($key -like 'COOKIE_*') {
            if ($key -eq 'COOKIE_SHARED' -and $value -cnotmatch '^[01]$') {
                throw 'COOKIE_SHARED must be 0 or 1.'
            }
            if (($key -eq 'COOKIE_SHARED' -and $value -eq '1') -or ($key -eq 'COOKIE_OWNER_ID' -and $value.Trim())) {
                if ($cookiePolicy) { throw 'Choose a single cookie policy.' }
                $cookiePolicy = $true
            }
        } elseif ($key -eq 'DEPLOYMENT_ENV') {
            if ($value -cne $environment) { throw "Expected DEPLOYMENT_ENV=$environment for this target." }
        } else {
            if ($value -cnotmatch '^[01]$') { throw 'DEPLOY_SMOKE must be 0 or 1.' }
            $smoke = $value
        }
    }
    return @{Environment=$environment; Smoke=($smoke -eq '1'); CookiePolicy=$cookiePolicy}
}

function Get-Checkout {
    $result = @{Branch='unknown'; Commit='unknown'}
    if ((Test-Path -LiteralPath '.git') -and (Get-Command git -ErrorAction SilentlyContinue)) {
        $ErrorActionPreference = 'Continue'
        $sha = & git rev-parse --verify HEAD 2>$null
        if ($LASTEXITCODE -eq 0 -and $sha -cmatch '^[a-f0-9]{40}$') { $result.Commit = $sha }
        $branch = & git branch --show-current 2>$null
        if ($LASTEXITCODE -eq 0 -and $branch -cmatch '^[A-Za-z0-9._/-]{1,120}$') { $result.Branch = $branch }
    }
    return $result
}

function Get-ImageId($ref) {
    $id = Invoke-Engine image inspect --format '{{.Id}}' $ref
    if ($id -cnotmatch '^sha256:[0-9a-f]{64}$') { throw 'Invalid image ID.' }
    return $id
}

function Wait-Healthy($container, $expected, $port, $guarded = $true) {
    for ($i = 0; $i -lt 12; $i++) {
        $state = Invoke-Engine container inspect --format '{{.Image}}:{{.State.Running}}' $container
        if ($state -eq "${expected}:true") {
            $body = & curl.exe --noproxy '*' -sf -m 5 "http://127.0.0.1:$port/healthz"
            if ($LASTEXITCODE -eq 0 -and $body -eq 'ok') {
                if ($guarded) {
                    $proof = Invoke-Engine exec -u app $container python -I -S /app/egress_guard.py check
                    if ($proof -isnot [string] -or $proof -cne 'reelsense-egress-v1') { throw 'Runtime egress verification failed.' }
                } else {
                    Write-Warning 'Legacy image running without verified SEC-01 enforcement.'
                }
                return
            }
        }
        Start-Sleep -Seconds 5
    }
    throw 'Image identity or health check failed.'
}

function Publish-Extractor($lines) {
    $target = Join-Path $PSScriptRoot 'extractor.approved.lock'
    $temp = "$target.tmp"
    try {
        [IO.File]::WriteAllLines($temp, [string[]]$lines, [Text.Encoding]::ASCII)
        if ([IO.File]::Exists($target)) { [IO.File]::Replace($temp, $target, "$target.previous") }
        else { [IO.File]::Move($temp, $target) }
    } finally {
        if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
    }
}

# Only the named application can own its environment's bridge. The shared
# bridge is selected by legacy state or explicit rollback, never by .env.
function Get-AppNetwork($path, $stage) {
    $prefix = if ($stage) { 'reelsense-staging' } else { 'reelsense-prod' }
    $selected = $null
    if (Test-Path -LiteralPath $path -PathType Leaf) {
        foreach ($line in [IO.File]::ReadAllLines((Resolve-Path -LiteralPath $path).Path)) {
            if ($line -notmatch '^\s*REELSENSE_NETWORK\b') { continue }
            if ($selected -or $line -cnotmatch "^REELSENSE_NETWORK=($prefix(?:-[a-z0-9][a-z0-9_-]{0,31})?)$") {
                throw "Set REELSENSE_NETWORK once to $prefix or a valid target-specific name."
            }
            $selected = $Matches[1]
        }
    }
    return @{Name=$(if ($selected) { $selected } else { $prefix }); Explicit=[bool]$selected}
}

function Get-Memberships($id) {
    $map = Invoke-Engine container inspect --format '{{json .NetworkSettings.Networks}}' $id | ConvertFrom-Json
    if (!$map) { throw 'Cannot verify Docker network membership.' }
    foreach ($key in $map.PSObject.Properties.Name) {
        if ($key -cnotmatch '^[a-zA-Z0-9][a-zA-Z0-9_.-]*$') { throw 'Unsupported network name.' }
        $key
    }
}

function Assert-Memberships($id, [string[]]$expected) {
    $actual = @(Get-Memberships $id)
    if ($actual.Count -ne $expected.Count -or ($expected | Where-Object { $actual -cnotcontains $_ })) {
        throw 'Unexpected Docker network membership.'
    }
}

function Confirm-Bridge($bridge, $app) {
    if (@(Invoke-Engine network ls --format '{{.Name}}') -cnotcontains $bridge) {
        $null = Invoke-Engine network create --driver bridge $bridge
    }
    $type = Invoke-Engine network inspect --format '{{.Name}}:{{.Driver}}:{{.Internal}}' $bridge
    if ($type -cne "${bridge}:bridge:false") { throw 'Expected a user-defined bridge with outbound connectivity.' }
    if ($bridge -cne 'reelsense') {
        $peers = Invoke-Engine network inspect --format '{{json .Containers}}' $bridge | ConvertFrom-Json
        if ($peers) {
            foreach ($peer in $peers.PSObject.Properties.Value) {
                if ($peer.Name -cnotin @($app,'reelsense-tunnel')) { throw 'Unexpected peer on dedicated bridge.' }
            }
        }
    }
}

function Connect-Origin($bridge, $allowConnect) {
    $tunnel = 'reelsense-tunnel'
    if ((Invoke-Engine container inspect --format '{{.State.Running}}' $tunnel) -ne 'true') {
        throw 'Shared tunnel must be running.'
    }
    $before = @(Get-Memberships $tunnel)
    if ($before -cnotcontains 'reelsense') { throw 'Shared tunnel membership missing. Check unrelated routes.' }
    if ($before -cnotcontains $bridge) {
        if (!$allowConnect) { throw 'Tunnel membership missing. Use explicit network migration.' }
        $null = Invoke-Engine network connect --gw-priority=-1 $bridge $tunnel
        Assert-Memberships $tunnel ($before + $bridge)
    }
}

function Test-OriginRoute($app, $imageId) {
    # Reuse the trusted application image. No env file, mounts or credentials.
    $check = "import http.client as h; c=h.HTTPConnection('$app',8010,timeout=5); " +
             "c.request('GET','/healthz'); r=c.getresponse(); " +
             "raise SystemExit(0 if r.status==200 and r.read(3)==b'ok' else 1)"
    $null = Invoke-Engine run --rm --network container:reelsense-tunnel --user 10001 --read-only --cap-drop ALL --entrypoint python $imageId -B -c $check
}

function Test-GuardImage($id) {
    $labels = Invoke-Engine image inspect --format '{{json .Config.Labels}}' $id | ConvertFrom-Json
    $version = $labels.'reelsense.egress'
    if ($null -ne $version -and $version -cne 'v1') { throw 'Unknown egress policy version.' }
    return ($version -ceq 'v1')
}

# A supervised updater marks its service. Its own procedure is the only safe replacement.
function Test-Managed($container, $imageId) {
    foreach ($labels in @((Invoke-Engine container inspect --format '{{json .Config.Labels}}' $container | ConvertFrom-Json),
                          (Invoke-Engine image inspect --format '{{json .Config.Labels}}' $imageId | ConvertFrom-Json))) {
        if (!$labels) { continue }
        foreach ($key in $labels.PSObject.Properties.Name) {
            if ($key -cin @('reelsense.weekly','reelsense.managed')) { return $true }
        }
    }
    return $false
}

function Start-Release {
    $moving = $Mode -in @('Migrate','RestoreShared')
    if ($moving -and ([bool]$Production -eq [bool]$Auth)) {
        throw 'Select exactly one migration target with -Auth or -Production.'
    }
    if (!$moving -and $Production) { throw '-Production only applies to network migration or rollback.' }
    if ($Mode -eq 'Tunnel') { Start-Tunnel; return }
    $name = 'reelsense-server'
    $image = 'reelsense-server'
    $volume = 'transcribe-mcp-data'
    $legacy = 'transcribe-mcp'
    $envFile = '.env'
    $cookie = 'cookies.txt'
    $port = 8010
    if ($Auth) {
        if ($Mode -eq 'Update') { throw 'Extractor refresh is production-only.' }
        $name = 'reelsense-server-auth'
        $image = 'reelsense-server:auth'
        $volume = 'transcribe-mcp-auth-data'
        $legacy = 'transcribe-mcp-auth'
        $envFile = '.env.auth'
        $cookie = 'cookies.auth.txt'
        $port = 8011
    }
    if (!(Test-Path -LiteralPath $envFile -PathType Leaf)) { throw "Missing $envFile." }
    $envFile = (Resolve-Path -LiteralPath $envFile).Path
    Write-Host "Configuration file: $envFile"
    $options = Get-LaunchOptions $envFile $Auth
    $config = Get-AppNetwork $envFile $Auth
    $bridge = $config.Name
    $checkout = Get-Checkout
    $limits = Get-Limits $envFile
    Write-Host "Environment=$($options.Environment) container=$name target=$image host_port=$port"
    Write-Host "Checkout branch=$($checkout.Branch) commit=$($checkout.Commit)"
    Write-Host "Docker limits: $($limits -join ' ')"
    $null = Get-Command curl.exe
    if ((Invoke-Engine info --format '{{.OSType}}') -ne 'linux') { throw 'Docker Linux containers required.' }
    $names = @(Invoke-Engine ps -a --format '{{.Names}}')
    if ($names -contains $name -and $names -contains $legacy) { throw 'Ambiguous legacy container. Inspect manually.' }
    $old = $null
    $nonce = [guid]::NewGuid().ToString('N')
    if ($names -contains $name -or $names -contains $legacy) {
        $oldName = if ($names -contains $name) { $name } else { $legacy }
        $old = Invoke-Engine container inspect --format '{{.Id}}' $oldName
        $previous = Invoke-Engine container inspect --format '{{.Image}}' $old
        if ((Get-ImageId $previous) -ne $previous) { throw 'Recovery image unavailable.' }
        if (Test-Managed $old $previous) { throw 'This service is managed by a supervised updater. Use its deployment procedure.' }
        $previousGuarded = Test-GuardImage $previous
        $wasRunning = (Invoke-Engine container inspect --format '{{.State.Running}}' $old) -eq 'true'
        $mounts = Invoke-Engine container inspect --format '{{json .Mounts}}' $old | ConvertFrom-Json
        if (!($mounts | Where-Object { $_.Destination -eq '/data' -and $_.Name -eq $volume })) {
            throw 'Unexpected /data volume. Refusing to switch stores.'
        }
        if ($Auth -and ($mounts | Where-Object {
            $_.Destination -like '/cookies*' -and $_.Source -notmatch '[\\/]cookies\.auth\.txt$'
        })) { throw 'Existing staging cookie mount is unsafe for rollback. Isolate it before migration.' }
        $original = @(Get-Memberships $old)
        if ($original.Count -ne 1 -or $original[0] -cnotin @('reelsense',$config.Name)) {
            throw 'Unexpected application networks. Check REELSENSE_NETWORK and existing memberships.'
        }
        if ($moving -and !$wasRunning) { throw 'Network migration requires a running application.' }
        if ($Mode -eq 'RestoreShared') { $bridge = 'reelsense' }
        elseif ($original[0] -ceq 'reelsense' -and !$moving) {
            if ($config.Explicit) { throw 'Use -Mode Migrate to leave the shared bridge.' }
            $bridge = 'reelsense'
            Write-Host 'Legacy shared bridge retained. Schedule explicit migration.'
        }
    } elseif ($Mode -eq 'Update' -or $moving) { throw 'Existing container required.' }
    Write-Host "Application network=$bridge"
    if ($moving -and $names -cnotcontains 'reelsense-tunnel') { throw 'Expected existing shared tunnel.' }
    if ($moving -and $original[0] -ceq $bridge) {
        Confirm-Bridge $bridge $name
        Connect-Origin $bridge $true
        Wait-Healthy $old $previous $port $previousGuarded
        Test-OriginRoute $name $previous
        Write-Host 'Already on requested network.'
        return
    }

    if ($old -and $wasRunning -and $previousGuarded) {
        # Do not remove a working service without a verified recovery target.
        $proof = Invoke-Engine exec -u app $old python -I -S /app/egress_guard.py check
        if ($proof -isnot [string] -or $proof -cne 'reelsense-egress-v1') { throw 'Recovery policy verification failed.' }
    }
    if ($old -and $wasRunning -and !$previousGuarded) {
        if (!$AllowLegacyRollback) {
            throw 'First guarded cutover requires explicit -AllowLegacyRollback to restore the current unfiltered service on failure.'
        }
        Write-Warning 'First cutover only: automatic rollback would restore the previous unfiltered service.'
    }
    if ($old) {
        $stamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
        $recovery = "${name}:recovery-$stamp-$nonce"
        Invoke-Engine tag $previous $recovery
        if ((Get-ImageId $recovery) -ne $previous) { throw 'Recovery tag verification failed.' }
        Write-Host "Recovery image $recovery = $previous"
    }
    $source = $image
    if ($moving) { $source = $previous }
    elseif ($Mode -ne 'Run') {
        $source = "${name}:candidate"
        $build = @('build','--progress=plain','-t',$source)
        if ($Mode -eq 'Update') { $build += @('--build-arg',"YTDLP_BUILD=$nonce") }
        if ($checkout.Commit -ne 'unknown') { $build += @('--build-arg',"GIT_SHA=$($checkout.Commit)") }
        & docker @build .
        if ($LASTEXITCODE -ne 0) { throw 'Candidate build failed.' }
    }
    $candidate = Get-ImageId $source
    Write-Host "Candidate $candidate"
    if (!(Test-GuardImage $candidate)) { throw 'Candidate lacks SEC-01 support. Rebuild before replacement.' }
    $guard = @('--cap-drop','ALL','--security-opt','no-new-privileges')
    foreach ($cap in 'NET_ADMIN','SETPCAP','SETUID','SETGID','CHOWN','DAC_OVERRIDE','FOWNER') {
        $guard += @('--cap-add',$cap)
    }
    # Exercise the real entrypoint without any host mounts, shared data, network or ports.
    $guardProbe = @('run','--rm','--network','none') + $limits + $guard +
        @('--env-file',$envFile,'-e','COOKIES_FILE=',$candidate,'python','-I','-S','/app/egress_guard.py','check')
    try { $proof = Invoke-Engine @guardProbe }
    catch { throw 'SEC-01 preflight failed. Check nftables support, privilege drop and REELSENSE_DENY_CIDRS.' }
    if ($proof -isnot [string] -or $proof -cne 'reelsense-egress-v1') { throw 'SEC-01 preflight proof missing.' }
    Write-Host 'SEC-01 preflight passed.'
    $settings = @('--env-file',$envFile,'-e','COOKIES_FILE=')
    if (Test-Path -LiteralPath $cookie -PathType Leaf) {
        $settings = @('--env-file',$envFile,'-v',"${PSScriptRoot}\${cookie}:/cookies/cookies.txt:ro",
                      '-e','COOKIES_FILE=/cookies/cookies.txt')
    }

    $settings += @('-e',"DEPLOYMENT_ENV=$($options.Environment)")
    # No service port, OAuth volume or provider traffic during validation.
    $probe = @('run','--rm','--network','none') + $limits + $settings +
             @('--user','10001','--entrypoint','python',$candidate,'/app/preflight.py')
    try { $manifest = @(Invoke-Engine @probe) }
    catch { throw "Preflight failed. Check $envFile, Docker resources and image compatibility." }
    if ($manifest.Count -and $manifest[0] -cmatch '^Image commit=([0-9a-f]{40}|unknown) concurrency=[0-9]+ download_MiB=[0-9]+ frame_MiB=[0-9]+(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?$') {
        Write-Host $manifest[0]
        $manifest = @($manifest | Select-Object -Skip 1)
    } else {
        Write-Host 'Older image: build metadata and effective frame limit unavailable. Rebuild to enable.'
    }
    if ($manifest.Count -and $manifest[0] -ceq 'Cookie policy verified SEC-02A') {
        $manifest = @($manifest | Select-Object -Skip 1)
    } elseif ($options.CookiePolicy) {
        throw 'Image lacks validated cookie policy. Rebuild before replacement.'
    }
    if ($manifest.Count -lt 1 -or $manifest[0] -notlike 'yt-dlp*==*') { throw 'Invalid extractor manifest.' }
    foreach ($line in $manifest) {
        if ($line -cnotmatch '^[a-z0-9-]+(\[default,curl-cffi\])?==[0-9][a-zA-Z0-9.]+$') {
            throw 'Unsafe extractor manifest.'
        }
    }
    if ($old -and !$AllowExtractorDowngrade) {
        # Also covers an earlier refresh performed before local lock promotion existed.
        $current = Invoke-Engine run --rm --network none --entrypoint yt-dlp $previous --version
        $proposed = Invoke-Engine run --rm --network none --entrypoint yt-dlp $candidate --version
        if ([version]$proposed -lt [version]$current) {
            throw 'Extractor downgrade refused. Review the approved lock and explicit downgrade procedure.'
        }
    }
    if ($Mode -eq 'Update') { Write-Host ($manifest -join ' ') }
    Confirm-Bridge $bridge $name
    if ($names -ccontains 'reelsense-tunnel') { Connect-Origin $bridge $moving }
    if ($old) { Invoke-Engine tag $previous "${name}:prev" }
    $create = @('create','--name',"$name-new-$nonce",'--network',$bridge) + $limits + $guard + $settings +
              @('-v',"${volume}:/data",'-p',"127.0.0.1:${port}:8010",'--restart','unless-stopped',$candidate)
    $new = Invoke-Engine @create
    try {
        if ($old) {
            if ($wasRunning) { $null = Invoke-Engine stop $old }
            $null = Invoke-Engine rename $old "$name-old-$nonce"
        }
        $null = Invoke-Engine rename $new $name
        $null = Invoke-Engine start $new
        Wait-Healthy $new $candidate $port
        Assert-Memberships $new @($bridge)
        if ($names -ccontains 'reelsense-tunnel') { Connect-Origin $bridge $false }
        if ($moving) { Test-OriginRoute $name $candidate }
        if ($Mode -eq 'Update' -or ($Mode -eq 'Deploy' -and $options.Smoke)) {
            Write-Host 'Checking public extractor fixture without account cookies.'
            Invoke-Engine exec -u app -e HOME=/home/app -e COOKIES_FILE= -e COOKIE_SHARED=0 -e COOKIE_OWNER_ID= $new sh /app/smoke.sh
        }
        Invoke-Engine tag $candidate $image
        if ($Mode -eq 'Update') { Publish-Extractor $manifest }
    } catch {
        Write-Host 'Cutover failed. Restoring previous container.'
        $null = Invoke-Engine rm -f $new
        if ($old) {
            if ((Invoke-Engine container inspect --format '{{.Name}}' $old) -ne "/$oldName") {
                $null = Invoke-Engine rename $old $oldName
            }
            if ($wasRunning) {
                $null = Invoke-Engine start $old
                Wait-Healthy $old $previous $port $previousGuarded
            }
            Assert-Memberships $old $original
            Invoke-Engine tag $previous $image
            if ((Get-ImageId $image) -ne $previous) { throw 'Rollback tag verification failed.' }
            Write-Host "Restored $previous"
        }
        throw 'Release failed.'
    }
    if ($old) { $null = Invoke-Engine rm $old }
    Write-Host "Healthy $name running $candidate"
}

# Explicit tunnel recreation only. Never called by an application deployment.
function Start-Tunnel {
    if ($Auth) { throw 'One tunnel serves both targets.' }
    $token = $null
    foreach ($line in [IO.File]::ReadAllLines((Resolve-Path -LiteralPath '.env').Path)) {
        if ($line -notmatch '^\s*CLOUDFLARE_TUNNEL_TOKEN\b') { continue }
        if ($token -or $line -cnotmatch '^CLOUDFLARE_TUNNEL_TOKEN=([a-zA-Z0-9_+/=-]+)$') {
            throw 'Invalid or duplicate tunnel token.'
        }
        $token = $Matches[1]
    }
    if (!$token) { throw 'Missing tunnel token in .env.' }
    $name = 'reelsense-tunnel'
    $names = @(Invoke-Engine ps -a --format '{{.Names}}')
    $prior = $null
    $networks = @('reelsense')
    if ($names -ccontains $name) {
        $prior = Invoke-Engine container inspect --format '{{.Id}}' $name
        $labels = Invoke-Engine container inspect --format '{{json .Config.Labels}}' $prior | ConvertFrom-Json
        if ($labels.'com.docker.compose.project') { throw 'Use the original Compose project for this tunnel.' }
        $networks += @(Get-Memberships $prior)
    }
    Confirm-Bridge 'reelsense' $null
    foreach ($stage in @($false,$true)) {
        $app = if ($stage) { 'reelsense-server-auth' } else { 'reelsense-server' }
        $path = if ($stage) { '.env.auth' } else { '.env' }
        $config = Get-AppNetwork $path $stage
        if ($names -ccontains $app) {
            $active = @(Get-Memberships $app)
            if ($active.Count -ne 1 -or $active[0] -cnotin @('reelsense',$config.Name)) {
                throw 'Check application network configuration before tunnel recreation.'
            }
            $networks += $active
        } elseif ($config.Explicit) {
            Confirm-Bridge $config.Name $app
            $networks += $config.Name
        }
    }
    $networks = @($networks | Select-Object -Unique)
    Write-Host "Tunnel networks: $($networks -join ', ')"
    $nonce = [guid]::NewGuid().ToString('N')
    $command = @('create','--name',"$name-new-$nonce",'--restart','unless-stopped','-e','TUNNEL_TOKEN')
    foreach ($net in $networks) {
        $endpoint = if ($net -ceq 'reelsense') { 'name=reelsense,gw-priority=1' } else { $net }
        $command += @('--network',$endpoint)
    }
    $command += @('cloudflare/cloudflared:2026.11.0','tunnel','--no-autoupdate','run')
    $saved = $env:TUNNEL_TOKEN
    try {
        $env:TUNNEL_TOKEN = $token
        $replacement = Invoke-Engine @command
    } finally { $env:TUNNEL_TOKEN = $saved }
    $renamed = $false
    try {
        Assert-Memberships $replacement $networks
        $null = Invoke-Engine start $replacement
        Assert-Memberships $replacement $networks
        $ready = $false
        for ($i=0; $i -lt 30; $i++) {
            # cloudflared logs to stderr. Never echo the connector log or token.
            $ErrorActionPreference = 'Continue'
            $logs = & docker logs --tail 100 $replacement 2>&1
            $ErrorActionPreference = 'Stop'
            if ($LASTEXITCODE -eq 0 -and ($logs -match 'Registered tunnel connection')) { $ready = $true; break }
            Start-Sleep -Seconds 2
        }
        if (!$ready -or (Invoke-Engine container inspect --format '{{.State.Running}}' $replacement) -ne 'true') {
            throw 'Tunnel registration failed.'
        }
        if ($prior) {
            $null = Invoke-Engine rename $prior "$name-old-$nonce"
            $renamed = $true
        }
        $null = Invoke-Engine rename $replacement $name
        Assert-Memberships $name $networks
    } catch {
        $null = Invoke-Engine rm -f $replacement
        if ($renamed) { $null = Invoke-Engine rename $prior $name }
        throw 'Tunnel replacement failed. Check the original connector.'
    }
    if ($prior) { $null = Invoke-Engine rm -f $prior }
    Write-Host 'Tunnel registered. Verify all published routes.'
}

if ($MyInvocation.InvocationName -ne '.') {
    try { Start-Release }
    catch { Write-Host "Release stopped: $($_.Exception.Message)"; exit 1 }
}
