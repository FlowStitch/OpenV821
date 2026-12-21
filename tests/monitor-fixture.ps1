$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$errors = $null
[void][System.Management.Automation.Language.Parser]::ParseFile(
    (Join-Path $repo 'scripts/Monitor-OpenV821.ps1'), [ref]$null, [ref]$errors)
if ($errors) { throw ($errors | Out-String) }
. (Join-Path $repo 'scripts/MonitorTelemetry.ps1')
function Log($Text) { $script:lastEvent = $Text }
function Stop-Owned($Process) {
    if ($Process) { throw 'An offline fixture must not start a process.' }
}
$first = @{cpu_total=100; cpu_idle=60; shell_pid=10; shell_start=20; shell_ticks=5}
$next = @{cpu_total=200; cpu_idle=100; shell_pid=10; shell_start=20; shell_ticks=15}
Compare-Health $first $next
if ($next.cpu_percent -ne 60 -or $next.shell_percent -ne 10) { throw 'CPU deltas are incorrect.' }
$changed = @{cpu_total=300; cpu_idle=200; shell_pid=10; shell_start=25; shell_ticks=2}
Compare-Health $next $changed
if ($changed.shell_percent -or $script:lastEvent -notlike 'shell*changed') {
    throw 'PID reuse must be logged without a CPU delta.'
}
$pending = @{Task=[System.Threading.Tasks.TaskCompletionSource[int]]::new().Task;
    Process=$null; Deadline=6; Ping=[System.IO.MemoryStream]::new(); StartError='fixture unavailable'}
if (Finish-Health $pending 2) { throw 'Probe unexpectedly blocked or completed early.' }
$result = Finish-Health $pending 6
if ($result.Ssh -or $result.Error -ne 'fixture unavailable') { throw 'Invalid probe failure result.' }
Add-Type -Path (Join-Path $repo 'scripts/MonitorJpegCounter.cs')
$counter = [OpenV821JpegCounter]::new(1)
$counter.Accept([byte[]]@(255),1)
$counter.Accept([byte[]]@(216,1,255,217,255,216,2,255,217),9)
$timing = $counter.TakeTiming()
if ($counter.Frames -ne 2 -or $timing[4] -ne 1) { throw 'Frame or batch count mismatch.' }
$counter.ResetBoundary()
$counter.Accept([byte[]]@(1,255,217),3)
if ($counter.Frames -ne 2) { throw 'Counted a frame without a start marker.' }
