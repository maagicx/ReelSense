# Shared Windows Docker Desktop cutover. Never interpolate .env lines into cmd.exe.
param([ValidateSet('Run','Update','Deploy')][string]$Mode = 'Run', [switch]$Auth, [switch]$AllowExtractorDowngrade)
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
      '--log-opt',"max-file=$($values.RS_LOG_FILES)",'--init','--cpus',$values.RS_CPUS,
      '--memory',$values.RS_MEMORY,'--pids-limit',$values.RS_PIDS,
      '--tmpfs',"/scratch:rw,nosuid,nodev,noexec,size=$($values.RS_SCRATCH),uid=10001,gid=10001,mode=0700")
}

function Get-LaunchOptions($path, $stage) {
    $environment = if ($stage) { 'staging' } else { 'production' }
    $smoke = '1'
    $seen = @{}
    foreach ($line in [IO.File]::ReadAllLines($path)) {
        if ($line -notmatch '^\s*(DEPLOYMENT_ENV|DEPLOY_SMOKE)\b') { continue }
        if ($line -cnotmatch '^(DEPLOYMENT_ENV|DEPLOY_SMOKE)=(.*)$') { throw 'Malformed deployment option.' }
        $key = $Matches[1]
        $value = $Matches[2]
        if ($seen[$key]) { throw "Duplicate $key." }
        $seen[$key] = $true
        if ($key -eq 'DEPLOYMENT_ENV') {
            if ($value -cne $environment) { throw "Expected DEPLOYMENT_ENV=$environment for this target." }
        } else {
            if ($value -cnotmatch '^[01]$') { throw 'DEPLOY_SMOKE must be 0 or 1.' }
            $smoke = $value
        }
    }
    return @{Environment=$environment; Smoke=($smoke -eq '1')}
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

function Wait-Healthy($container, $expected, $port) {
    for ($i = 0; $i -lt 12; $i++) {
        $state = Invoke-Engine container inspect --format '{{.Image}}:{{.State.Running}}' $container
        if ($state -eq "${expected}:true") {
            $body = & curl.exe --noproxy '*' -sf -m 5 "http://127.0.0.1:$port/healthz"
            if ($LASTEXITCODE -eq 0 -and $body -eq 'ok') { return }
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

function Start-Release {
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
        $wasRunning = (Invoke-Engine container inspect --format '{{.State.Running}}' $old) -eq 'true'
        $mounts = Invoke-Engine container inspect --format '{{json .Mounts}}' $old | ConvertFrom-Json
        if (!($mounts | Where-Object { $_.Destination -eq '/data' -and $_.Name -eq $volume })) {
            throw 'Unexpected /data volume. Refusing to switch stores.'
        }
        if ($Auth -and ($mounts | Where-Object {
            $_.Destination -like '/cookies*' -and $_.Source -notmatch '[\\/]cookies\.auth\.txt$'
        })) { throw 'Existing staging cookie mount is unsafe for rollback. Isolate it before migration.' }
        $stamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
        $recovery = "${name}:recovery-$stamp-$nonce"
        Invoke-Engine tag $previous $recovery
        if ((Get-ImageId $recovery) -ne $previous) { throw 'Recovery tag verification failed.' }
        Write-Host "Recovery image $recovery = $previous"
    } elseif ($Mode -eq 'Update') { throw 'No existing container to update.' }

    $source = $image
    if ($Mode -ne 'Run') {
        $source = "${name}:candidate"
        $build = @('build','--progress=plain','-t',$source)
        if ($Mode -eq 'Update') { $build += @('--build-arg',"YTDLP_BUILD=$nonce") }
        if ($checkout.Commit -ne 'unknown') { $build += @('--build-arg',"GIT_SHA=$($checkout.Commit)") }
        & docker @build .
        if ($LASTEXITCODE -ne 0) { throw 'Candidate build failed.' }
    }
    $candidate = Get-ImageId $source
    Write-Host "Candidate $candidate"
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
    if (@(Invoke-Engine network ls --format '{{.Name}}') -notcontains 'reelsense') {
        $null = Invoke-Engine network create reelsense
    }
    if ($old) { Invoke-Engine tag $previous "${name}:prev" }
    $create = @('create','--name',"$name-new-$nonce",'--network','reelsense') + $limits + $settings +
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
        if ($Mode -eq 'Deploy' -and $options.Smoke) {
            Write-Host 'Checking public extractor fixture without account cookies.'
            Invoke-Engine exec -u app -e HOME=/home/app -e COOKIE_OWNER_ID= $new sh /app/smoke.sh
        } elseif ($Mode -eq 'Update') {
            Invoke-Engine exec -u app -e HOME=/home/app $new sh /app/smoke.sh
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
                Wait-Healthy $old $previous $port
            }
            Invoke-Engine tag $previous $image
            if ((Get-ImageId $image) -ne $previous) { throw 'Rollback tag verification failed.' }
            Write-Host "Restored $previous"
        }
        throw 'Release failed.'
    }
    if ($old) { $null = Invoke-Engine rm $old }
    Write-Host "Healthy $name running $candidate"
}

if ($MyInvocation.InvocationName -ne '.') {
    try { Start-Release }
    catch { Write-Host "Release stopped: $($_.Exception.Message)"; exit 1 }
}
