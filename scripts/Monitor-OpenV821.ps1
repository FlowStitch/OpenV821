#requires -Version 7.2
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ipaddress]$CameraAddress,
    [Parameter(Mandatory)][string]$IdentityFile,
    [Parameter(Mandatory)][string]$KnownHostsFile,
    [ValidateSet(1,24,72)][int]$Hours = 1,
    [ValidateRange(5,604800)][int]$DurationSeconds,
    [switch]$DetailedHealth,
    [switch]$HealthOnly,
    [ValidateRange(1,100000)][int]$JpegSampleEvery,
    [ValidateRange(5,300)][int]$SampleSeconds = 15,
    [string]$OutputDirectory = (Join-Path ([IO.Path]::GetTempPath()) 'OpenV821-monitoring')
)
$ErrorActionPreference = 'Stop'
if ($CameraAddress.AddressFamily -ne 'InterNetwork') { throw 'Supply the camera IPv4 address.' }
$address = $CameraAddress.IPAddressToString
$id = '{0:yyyyMMdd-HHmmss-fff}-{1}' -f [DateTimeOffset]::Now,$PID
$run = (New-Item -ItemType Directory -Path (Join-Path $OutputDirectory $id) -Force).FullName
$csv = Join-Path $run 'samples.csv'
$log = Join-Path $run 'monitor.log'
$stop = Join-Path $run 'stop.request'
$exe = (Get-Command ssh -CommandType Application).Source
$common = @('-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','ConnectTimeout=4',
    '-o','ServerAliveInterval=8','-o','ServerAliveCountMax=2','-o',('UserKnownHostsFile="' + (Resolve-Path -LiteralPath $KnownHostsFile).Path + '"'),
    '-o','GlobalKnownHostsFile=none','-o','StrictHostKeyChecking=yes','-i',(Resolve-Path -LiteralPath $IdentityFile).Path)
function Log([string]$Message) {
    Add-Content -LiteralPath $log -Value ('{0:o} {1}' -f [DateTimeOffset]::Now,$Message) -Encoding utf8
}
function Start-Ssh([string[]]$SshArguments) {
    $info = [Diagnostics.ProcessStartInfo]::new($exe)
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    foreach ($arg in ($common + $SshArguments)) { $info.ArgumentList.Add($arg) }
    [Diagnostics.Process]::Start($info)
}
function Stop-Owned($Process) {
    if ($null -eq $Process) { return }
    try { if (-not $Process.HasExited) { $Process.Kill() } } catch { }
    $Process.Dispose()
}
$probe = @(
    'printf "uptime="; awk ''{print $1}'' /proc/uptime'
    'grep -E ''^(MemTotal|MemFree|MemAvailable|Slab|SUnreclaim):'' /proc/meminfo | awk ''{gsub(":", "", $1); print $1 "=" $2}'''
    'printf "kernel="; dmesg | grep -Ei ''Oops|Call Trace|out of memory|segmentation fault|kernel panic|I/O error|BUG:'' | awk ''END {print NR+0}'''
    'if pidof mjpeg >/dev/null 2>&1; then echo capture=1; else echo capture=0; fi'
) -join "`n"
if ($DetailedHealth) {
    $probe += [Environment]::NewLine + (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'monitor-health-extra.sh') -Raw)
}
$probe = $probe.Replace([string][char]13,'')
. (Join-Path $PSScriptRoot 'MonitorTelemetry.ps1')
function Row($Health,[string]$Status,[long]$Frames,[long]$Delta,[string]$Event,$Timing=$null) {
    if ($null -eq $Timing) { $Timing = @($null,$null,$null,$null,$null) }
    $network = if ($Health.ContainsKey('Ping')) { $Health.Ping -or $Health.Ssh }
    [pscustomobject][ordered]@{
        Timestamp = [DateTimeOffset]::Now.ToString('o')
        NetworkAvailable = $network; IcmpReachable = $Health.Ping; SshAvailable = $Health.Ssh
        UptimeSeconds = $Health.uptime; MemoryTotalKiB = $Health.MemTotal
        MemoryFreeKiB = $Health.MemFree; MemoryAvailableKiB = $Health.MemAvailable
        SlabKiB = $Health.Slab; UnreclaimableSlabKiB = $Health.SUnreclaim
        KernelErrorLines = $Health.kernel; KernelWarningLines = $Health.warnings
        CpuPercent = $Health.cpu_percent; Load1 = $Health.load1; Load5 = $Health.load5; Load15 = $Health.load15
        MjpegPid = $Health.mjpeg_pid; MjpegRssKiB = $Health.mjpeg_rss; MjpegCpuPercent = $Health.mjpeg_percent
        ShellPid = $Health.shell_pid; ShellRssKiB = $Health.shell_rss; ShellCpuPercent = $Health.shell_percent
        TunnelPid = $Health.tunnel_pid; TunnelRssKiB = $Health.tunnel_rss; TunnelCpuPercent = $Health.tunnel_percent
        ReceivingThroughTunnel = if ($Health.ContainsKey('Ssh')) { $Status -eq 'Receiving' }
        TimedFrameBatches = $Timing[0]; FrameBatchMinMs = $Timing[1]; FrameBatchMeanMs = $Timing[2]
        FrameBatchMaxMs = $Timing[3]; CoalescedFrames = $Timing[4]
        MjpegStatus = $Status
        FramesSincePreviousSample = $Delta; TotalJpegFrames = $Frames; Event = $Event
    } | Export-Csv -LiteralPath $csv -Append -NoTypeInformation -Encoding utf8
}
$script:state = 'Initializing'
function State([string]$New,[string]$Detail = '') {
    if ($script:state -eq $New) { return }
    Log ('MJPEG {0} -> {1} {2}' -f $script:state,$New,$Detail)
    $script:state = $New
}
$limit = if ($DurationSeconds) { $DurationSeconds } else { [TimeSpan]::FromHours($Hours).TotalSeconds }
Log "Started PID=$PID duration=$limit seconds. To stop: $stop"
Row @{} $script:state 0 0 'Started'
$health = @{}
$framesReported = 0L
$tunnel = $client = $cancel = $response = $stream = $counter = $pendingHealth = $null
$request = $readTask = $null
$reason = 'Stop requested'
try {
    Add-Type -Path (Join-Path $PSScriptRoot 'MonitorJpegCounter.cs')
    $counter = [OpenV821JpegCounter]::new($JpegSampleEvery)
    $sampleDir = if ($JpegSampleEvery) { (New-Item -ItemType Directory (Join-Path $run 'private-jpegs')).FullName }
    $handler = [Net.Http.SocketsHttpHandler]::new()
    $handler.UseProxy = $false
    $client = [Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(8)
    $buffer = [byte[]]::new(32768)
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $nextSample = $nextStream = $lastFrame = 0.0
    if ($HealthOnly) { State 'HealthOnly' }
    while ($clock.Elapsed.TotalSeconds -lt $limit -and -not (Test-Path -LiteralPath $stop)) {
        $now = $clock.Elapsed.TotalSeconds
        if (-not $pendingHealth -and $now -ge $nextSample) {
            $pendingHealth = Start-Health $now
        }
        $finished = if ($pendingHealth) { Finish-Health $pendingHealth $now }
        if ($finished) {
            $pendingHealth = $null
            $previous = $health
            $health = $finished
            Compare-Health $previous $health
            if ($previous.Ssh -ne $health.Ssh) {
                if ($health.Ssh) { Log 'Pinned SSH reachable' } else { Log "SSH unavailable: $($health.Error)" }
            }
            if ($previous.Ping -ne $health.Ping) { Log "ICMP reachable: $($health.Ping)" }
            if ($previous.uptime -and $health.uptime -and [double]$health.uptime -lt [double]$previous.uptime) {
                Log "Camera uptime reset: $($previous.uptime) -> $($health.uptime) seconds"
            }
            if ($null -ne $health.kernel -and $health.kernel -ne $previous.kernel) {
                Log "Kernel error-signature count: $($health.kernel)"
            }
            Row $health $script:state $counter.Frames ($counter.Frames-$framesReported) $health.Error ($counter.TakeTiming())
            $framesReported = $counter.Frames
            $nextSample = $clock.Elapsed.TotalSeconds + $SampleSeconds
        }
        try {
            if ($tunnel -and $tunnel.HasExited) { throw "SSH tunnel ended: $($tunnel.StandardError.ReadToEnd().Trim())" }
            if ($request -and $request.IsCompleted) {
                $response = $request.GetAwaiter().GetResult()
                $request = $null
                if ([int]$response.StatusCode -eq 503) {
                    $health.capture = '1'
                    State 'InUse' 'Capture busy; no parallel capture started.'
                    $response.Dispose(); $response = $null
                    $cancel.Dispose(); $cancel = $null
                    $nextStream = $now + $SampleSeconds
                } else {
                    if (-not $response.IsSuccessStatusCode -or $response.Content.Headers.ContentType.MediaType -notlike 'multipart/*') {
                        throw "Unexpected preview response: HTTP $([int]$response.StatusCode)"
                    }
                    $stream = $response.Content.ReadAsStream()
                    $counter.ResetBoundary()
                    $lastFrame = $clock.Elapsed.TotalSeconds
                    $readTask = $stream.ReadAsync($buffer,0,$buffer.Length,$cancel.Token)
                }
            }
            if ($readTask) {
                if ($readTask.IsCompleted) {
                    $length = $readTask.GetAwaiter().GetResult()
                    if ($length -eq 0) { throw 'Preview connection closed' }
                    $prior = $counter.Frames
                    $counter.Accept($buffer,$length)
                    if ($counter.Frames -gt $prior) {
                        $lastFrame = $clock.Elapsed.TotalSeconds
                        State 'Receiving' 'Complete JPEG frames are arriving.'
                        if ($sampleDir) {
                            try { $counter.SaveSample($sampleDir) }
                            catch { Log 'Optional JPEG sample write failed'; $sampleDir = $null }
                        }
                    }
                    $readTask = $stream.ReadAsync($buffer,0,$buffer.Length,$cancel.Token)
                }
                if ($clock.Elapsed.TotalSeconds - $lastFrame -gt 12) { throw 'No complete JPEG for 12 seconds' }
            }
            if (-not $HealthOnly -and -not $request -and -not $readTask -and $now -ge $nextStream) {
                $nextStream = $now + 5
                if (-not $health.ContainsKey('Ssh')) { }
                elseif (-not $health.Ssh) { State 'Offline' }
                elseif ($health.capture -eq '1') { State 'InUse' 'Existing viewer retains the single capture slot.' }
                elseif (-not $tunnel) {
                    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
                    $listener.Start()
                    try { $port = $listener.LocalEndpoint.Port } finally { $listener.Stop() }
                    $local = '127.0.0.1:{0}:127.0.0.1:8080' -f $port
                    $tunnel = Start-Ssh @('-p','2223','-o','ExitOnForwardFailure=yes','-N','-L',$local,"root@$address")
                    $uri = 'http://127.0.0.1:{0}/cgi-bin/mjpeg?range=expand&cr=0&cb=0' -f $port
                    $nextStream = $now + 1.5
                    State 'Connecting'
                } else {
                    $cancel = [Threading.CancellationTokenSource]::new()
                    $request = $client.GetAsync($uri,[Net.Http.HttpCompletionOption]::ResponseHeadersRead,$cancel.Token)
                }
            }
        } catch {
            $detail = $_.Exception.GetBaseException().Message
            Log "MJPEG interruption: $detail"
            State 'Interrupted'
            Row $health $script:state $counter.Frames ($counter.Frames-$framesReported) $detail ($counter.TakeTiming())
            $framesReported = $counter.Frames
            if ($cancel) { $cancel.Cancel() }
            if ($stream) { $stream.Dispose() }
            if ($response) { $response.Dispose() }
            if ($cancel) { $cancel.Dispose() }
            $cancel = $stream = $response = $readTask = $request = $null
            Stop-Owned $tunnel
            $tunnel = $null
            $nextSample = 0
            $nextStream = $clock.Elapsed.TotalSeconds + 3
        }
        Start-Sleep -Milliseconds 150
    }
    if ($clock.Elapsed.TotalSeconds -ge $limit) { $reason = 'Duration elapsed' }
} catch {
    $reason = "Fatal error: $($_.Exception.GetBaseException().Message)"
    throw
} finally {
    if ($cancel) { $cancel.Cancel() }
    if ($stream) { $stream.Dispose() }
    if ($response) { $response.Dispose() }
    if ($client) { $client.Dispose() }
    if ($cancel) { $cancel.Dispose() }
    Stop-Owned $tunnel
    if ($pendingHealth) { $pendingHealth.Ping.Dispose(); Stop-Owned $pendingHealth.Process }
    if ($counter) { Row $health 'Stopped' $counter.Frames ($counter.Frames-$framesReported) $reason ($counter.TakeTiming()) }
    Log "Stopped: $reason"
}
