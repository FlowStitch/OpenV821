# Timing and accounting helpers. Safe to dot-source in offline tests.
function Start-Health([double]$Now) {
    $ping = [Net.NetworkInformation.Ping]::new()
    $task = $process = $out = $err = $message = $null
    try { $task = $ping.SendPingAsync($address,700) } catch { }
    try {
        $process = Start-Ssh @('-p','2222',"root@$address",$probe)
        $out = $process.StandardOutput.ReadToEndAsync()
        $err = $process.StandardError.ReadToEndAsync()
    } catch { $message = $_.Exception.GetBaseException().Message }
    @{ Ping = $ping; Task = $task; Process = $process; Out = $out; Err = $err;
       Deadline = $Now + 6; StartError = $message }
}

function Finish-Health($Pending,[double]$Now) {
    $p = $Pending.Process
    if ($Now -lt $Pending.Deadline -and
        (($Pending.Task -and -not $Pending.Task.IsCompleted) -or
         ($p -and (-not $p.HasExited -or -not $Pending.Out.IsCompleted -or
                   -not $Pending.Err.IsCompleted)))) { return }
    $r = @{Ssh=$false; Ping=$false}
    try {
        if ($Pending.Task -and $Pending.Task.IsCompletedSuccessfully) {
            $r.Ping = $Pending.Task.Result.Status -eq 'Success'
        }
        if (-not $p) { $r.Error = $Pending.StartError; return $r }
        if (-not $p.HasExited -or -not $Pending.Out.IsCompleted -or -not $Pending.Err.IsCompleted) {
            $r.Error = 'SSH probe timed out'
            return $r
        }
        if ($p.ExitCode -ne 0) {
            $r.Error = ($Pending.Err.GetAwaiter().GetResult() -split '[\r\n]+' |
                Where-Object { $_ } | Select-Object -First 1)
            if (-not $r.Error) { $r.Error = 'SSH probe failed' }
            return $r
        }
        foreach ($line in ($Pending.Out.GetAwaiter().GetResult() -split '\r?\n')) {
            if ($line -match '^([A-Za-z0-9_]+)=([0-9.]+)$') { $r[$Matches[1]] = $Matches[2] }
        }
        $r.Ssh = $true
    } catch { $r.Error = $_.Exception.GetBaseException().Message }
    finally { $Pending.Ping.Dispose(); Stop-Owned $p }
    $r
}

function Compare-Health($Previous,$Current) {
    if (-not $Previous.cpu_total -or -not $Current.cpu_total) { return }
    $total = [double]$Current.cpu_total - [double]$Previous.cpu_total
    $idle = [double]$Current.cpu_idle - [double]$Previous.cpu_idle
    if ($total -le 0 -or $idle -lt 0 -or $idle -gt $total) { return }
    $Current.cpu_percent = [math]::Round(100 * ($total - $idle) / $total, 2)
    foreach ($process in @('mjpeg','shell','tunnel')) {
        $start = $process + '_start'
        $id = $process + '_pid'
        $ticks = $process + '_ticks'
        if ($Previous[$start] -and $Current[$start]) {
            if ($Current[$start] -ne $Previous[$start] -or $Current[$id] -ne $Previous[$id]) {
                Log "$process process identity changed"
            } else {
                $used = [double]$Current[$ticks] - [double]$Previous[$ticks]
                if ($used -ge 0) {
                    $Current[$process + '_percent'] = [math]::Round(100 * $used / $total, 2)
                }
            }
        }
    }
}
