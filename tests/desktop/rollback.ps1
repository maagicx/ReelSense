__GETIMAGE__
function New-LabImage($targetTag, $role) {
    $seed = Invoke-Engine create --pull=never --network none --name "$name-seed" --label $owner $sourceImage python -B /app/lab.py serve
    $null = Get-LabId $seed
    $null = Invoke-Engine cp (Join-Path $work 'lab.py') "${seed}:/app/lab.py"
    # Only the never-started seed has its image captured. No mounts or credentials.
    $snapshot = Invoke-Engine container commit --change "LABEL reelsense.role=$role" $seed $targetTag
    Check-Lab ($snapshot -cne $sourceImage -and $snapshot -ceq (Get-ImageId $targetTag)) 'Snapshot failure.'
    $null = Invoke-Engine rm $seed
    return $snapshot
}
function Switch-Lab([string]$fault) {
    $nonce = [guid]::NewGuid().ToString('N')
    $oldName = $name
    $wasRunning = $true
    $original = @($bridge)

    $previous = Invoke-Engine container inspect --format '{{.Image}}' $old
    Check-Lab ($previous -ceq $base -and (Get-LabId $name) -ceq $old) 'Unexpected baseline.'
    $recovery = "${name}:recovery-$nonce"
    $tags.Add($recovery)
    Invoke-Engine tag $previous $recovery
    Check-Lab ((Get-ImageId $recovery) -ceq $previous) 'Recovery tag failed.'
    $settings = $settings + @('-e',"LAB_FAULT=$fault")
    if ($fault -eq 'preflight') { $settings += @('-e','PORT=9999') }
    $probe = @('run','--rm','--network','none') + $limits + $settings +
        @('--user','10001','--entrypoint','python',$candidate,'/app/preflight.py')
    try { $manifest = @(Invoke-Engine @probe) }
    catch {
        if ($fault -eq 'preflight') {
            Write-Failure $_ $null 'preflight/expected'
            if ($_.Exception.Data['exit'] -eq 1 -and ($_.Exception.Data['stderr'] -match 'Internal port must be 8010')) {
                return 'rejected'
            }
            throw 'Preflight failed for an unexpected reason.'
        }
        throw
    }
    Check-Lab ($fault -ne 'preflight' -and $manifest[0] -match 'concurrency=2 ') 'Unexpected preflight.'
__CUTOVER__
}
function Invoke-Rehearsal {
    $image = "${name}:current"
    $tag = "${name}:candidate"
    foreach ($t in @($tag,$image,"${name}:prev")) { $tags.Add($t) }
    $null = Invoke-Client $old seed
    $candidate = New-LabImage $tag 'candidate'
    Check-Lab ($candidate -cne $base) 'Need distinct images.'
    $stamp = Invoke-Engine container inspect --format '{{.State.StartedAt}}' $old
    foreach ($fault in 'preflight','health','smoke','success') {
        $script:phase = $fault
        Log-Lab "Rollback scenario=$fault"
        # The mutable test tag deliberately disagrees with the running container.
        Invoke-Engine tag $candidate $image
        $status = 'completed'
        try { $result = Switch-Lab $fault }
        catch {
            if ($_.Exception.Message -ne 'Release failed.') { throw }
            $status = 'restored'
        }
        $current = Get-LabId $name
        $expected = $base
        if ($fault -eq 'preflight') {
            Check-Lab ($result -eq 'rejected' -and $current -ceq $old -and
                (Invoke-Engine container inspect --format '{{.State.StartedAt}}' $old) -eq $stamp) 'Preflight touched old service.'
        } elseif ($fault -eq 'success') {
            $expected = $candidate
            Check-Lab ($status -eq 'completed' -and $current -cne $old) 'Positive cutover failed.'
        } else {
            Check-Lab ($status -eq 'restored' -and $current -ceq $old) 'Did not restore original container.'
        }
        Wait-Healthy $current $expected $port
        Assert-Memberships $current @($bridge)
        if ($fault -ne 'preflight') {
            Check-Lab ((Get-ImageId $image) -ceq $expected -and (Get-ImageId "${name}:prev") -ceq $base) 'Tag drift.'
            Check-Lab ((Invoke-Client $current marker) -ceq $fault) 'Intended fault point not reached.'
        }
        Check-Lab ((Invoke-Client $current verify) -eq 'verified') 'Cache retention failure.'
        Log-Lab "PASS $fault identity, membership, persistent synthetic transcript and HTTP health."
    }
    Show-Metrics $current
}
