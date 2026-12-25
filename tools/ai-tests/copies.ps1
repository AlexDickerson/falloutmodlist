<#
Starts several copies of the game at once, each with its own plan, and records frame rates and load.

  .\copies.ps1 -Mo2 "<folder>\ModOrganizer.exe" -Loader "<game folder>\f4se_loader.exe" -Plan plan.txt -Out results\2-copies -Copies 2

All copies start from one launch of Mod Organizer, by this same script with -Inside, so that they share its virtual
folders. It refuses to start while the game or Mod Organizer runs, and only stops games it started.
Exit code 0: every copy played its plan and closed. 1: anything else, with the reason.
#>
param(
    [string] $Mo2,
    [Parameter(Mandatory)] [string] $Loader,
    [string] $Plan,                             # a file for all copies, or a folder with plan-1.txt, plan-2.txt and so on
    [Parameter(Mandatory)] [string] $Out,
    [int] $Copies = 1,
    [int] $DrawEvery = 1,                       # draw the world in every nth frame of a test; 0: never
    [string] $ModProfile = 'AI Tests',            # Mod Organizer's profile, never the one that is played
    [int] $Stagger = 15,                        # seconds between one copy running and the next start
    [double] $MaxMinutes = 20,
    [switch] $Inside,
    [string] $Logs = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games\Fallout4\F4SE')
)
$ErrorActionPreference = 'Stop'
$tests = Join-Path $Logs 'AITests'

if ($Inside) {
    # Mod Organizer started this one. Keeps running until the games are gone, and so does Mod Organizer.
    # Now and then a game hangs while F4SE is loaded into it, with next to no CPU time used. The reason is not known, so
    # that copy is started again.
    function Start-Copy([int] $Number) {
        $env:IRONMAN_COPY = "$Number"
        $env:IRONMAN_DRAW_EVERY = "$DrawEvery"
        # The argument is what Mod Organizer's own F4SE entry passes.
        $start = New-Object Diagnostics.ProcessStartInfo $Loader, '-forcesteamloader'
        $start.WorkingDirectory = Split-Path $Loader
        $start.UseShellExecute = $false
        $start.CreateNoWindow = $true
        $before = @(Get-Process -Name Fallout4 -ErrorAction Ignore | ForEach-Object { $_.Id })
        $process = [Diagnostics.Process]::Start($start)
        $game = $null
        foreach ($second in 1..40) {
            Start-Sleep -Seconds 1
            $game = Get-Process -Name Fallout4 -ErrorAction Ignore | Where-Object { $_.Id -notin $before } | Select-Object -First 1
            if ($game -and $game.CPU -gt 5) { return $true }
        }
        if ($game) { $game | Stop-Process -Force -ErrorAction Ignore }
        if (-not $process.HasExited) { $process | Stop-Process -Force -ErrorAction Ignore }
        return $false
    }
    foreach ($i in 1..$Copies) {
        foreach ($try in 1..3) {
            $alive = Start-Copy $i
            "$((Get-Date).ToString('HH:mm:ss')) copy $i, try $($try): $(if ($alive) { 'started' } else { 'hung, stopped' })" | Add-Content (Join-Path $Out 'starts.txt')
            if ($alive) { break }
            Start-Sleep -Seconds 5
        }
        Start-Sleep -Seconds $Stagger
    }
    while (Get-Process -Name Fallout4, f4se_loader -ErrorAction Ignore) { Start-Sleep -Seconds 2 }
    exit 0
}

if (Get-Process -Name Fallout4, ModOrganizer -ErrorAction Ignore) { Write-Output 'Fallout 4 or Mod Organizer is running, so nothing was started.'; exit 1 }
if (Test-Path $Out) { Write-Output "$Out already exists. Give each session its own folder."; exit 1 }
# One file is played by every copy. From a folder, copy n plays plan-n.txt.
function Get-Plan([int] $Number) { if (Test-Path $Plan -PathType Container) { Join-Path $Plan "plan-$Number.txt" } else { $Plan } }
$absent = @(1..$Copies | ForEach-Object { Get-Plan $_ } | Where-Object { -not (Test-Path $_) })
if ($absent) { Write-Output "Nothing was started, because there is no $($absent[0])."; exit 1 }
New-Item -ItemType Directory $Out | Out-Null
$Out = (Resolve-Path $Out).Path
$plans = foreach ($i in 1..$Copies) {
    $folder = Join-Path $tests "copy-$i"
    New-Item -ItemType Directory -Force $folder | Out-Null
    # Ours, and collected after each session. Older logs are kept by the plugins themselves.
    Remove-Item (Join-Path $folder 'trace.tsv') -ErrorAction Ignore
    Copy-Item (Get-Plan $i) (Join-Path $folder 'plan.txt')
    Join-Path $folder 'plan.txt'
}
# The game only takes a plan dated within the last minute.
function Update-Plans { foreach ($file in $plans) { try { [IO.File]::SetLastWriteTime($file, (Get-Date)) } catch { } } }
function Get-Games { @(Get-Process -Name Fallout4 -ErrorAction Ignore | Where-Object { $_.StartTime -ge $started }) }
# A game that shows another window than its own, such as an error box, won't go on by itself.
function Get-Box { Get-Games | Where-Object { $_.MainWindowTitle -and $_.MainWindowTitle -ne 'Fallout4' } | Select-Object -First 1 }

$load = Join-Path $Out 'load.csv'
'time,pid,cpu_seconds,working_set_mb,private_mb,free_ram_mb,gpu_percent,vram_mb,vram_total_mb' | Set-Content $load
$inner = "-NoProfile -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File \`"$PSCommandPath\`" -Inside -Loader \`"$Loader\`" -Out \`"$Out\`" -Copies $Copies -DrawEvery $DrawEvery -Stagger $Stagger"
$problem = $null
$most = 0
$boxes = 0
$started = Get-Date
try {
    Update-Plans
    Start-Process -FilePath $Mo2 -ArgumentList "-p `"$ModProfile`" run -c `"$(Split-Path $Loader)`" -a `"$inner`" `"$PSHOME\powershell.exe`""
    while ($true) {
        Start-Sleep -Seconds 3
        Update-Plans
        $games = Get-Games
        $most = [math]::Max($most, $games.Count)
        $age = ((Get-Date) - $started).TotalMinutes
        $gpu = try { (& nvidia-smi '--query-gpu=utilization.gpu,memory.used,memory.total' '--format=csv,noheader,nounits' | Select-Object -First 1) -replace ' ', '' } catch { ',,' }
        $free = [math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1KB)
        foreach ($g in $games) {
            "$((Get-Date).ToString('HH:mm:ss')),$($g.Id),$([math]::Round($g.CPU, 1)),$([math]::Round($g.WorkingSet64 / 1MB)),$([math]::Round($g.PrivateMemorySize64 / 1MB)),$free,$gpu" | Add-Content $load
        }
        if ($free -lt 3000 -and $games) { $problem = "Only $free MB of memory was left, so the games were stopped."; break }
        $box = Get-Box
        $boxes = if ($box) { $boxes + 1 } else { 0 }
        if ($boxes -ge 4) { $problem = "A game showed a window named '$($box.MainWindowTitle)', so the games were stopped."; break }
        $silent = @(1..$Copies | Where-Object { -not (Test-Path (Join-Path $tests "copy-$_\trace.tsv")) })
        if ($silent -and $games -and $age -gt 4 + $Copies * ($Stagger + 60) / 60) { $problem = "Copy $($silent -join ', ') recorded nothing in time, so the games were stopped."; break }
        if ($age -gt $MaxMinutes) { $problem = "Not finished after $MaxMinutes minutes, so the games were stopped."; break }
        if (-not $games -and $age -gt 5 -and $most -eq 0) { $problem = "The game didn't start within 5 minutes."; break }
        if (-not $games -and $most -gt 0 -and -not (Get-Process -Name ModOrganizer -ErrorAction Ignore)) { break }
    }
} finally {
    if ($problem) {
        Get-Games | Stop-Process -Force -ErrorAction Ignore
        Get-Process -Name f4se_loader -ErrorAction Ignore | Where-Object { $_.StartTime -ge $started } | Stop-Process -Force -ErrorAction Ignore
    }
    foreach ($file in $plans) { Remove-Item $file -ErrorAction Ignore }     # never leave a plan behind
}

$bad = @()
$missing = @()
foreach ($i in 1..$Copies) {
    $trace = Join-Path $tests "copy-$i\trace.tsv"
    $to = Join-Path $Out "copy-$i"
    New-Item -ItemType Directory $to | Out-Null
    Copy-Item (Get-Plan $i) (Join-Path $to 'plan.txt')
    if (Test-Path $trace) { Copy-Item $trace $to }
    foreach ($name in 'EnemyAwareness.log', 'AITestRunner.log') {
        $file = Join-Path $tests "copy-$i\$name"
        if ((Test-Path $file) -and (Get-Item $file).LastWriteTime -ge $started) { Copy-Item $file $to } else { $missing += "copy-$i\$name" }
    }
    if (-not (Test-Path $trace) -or -not (Select-String -Path $trace -Pattern "^suite\tfinished" -Quiet)) { $bad += $i }
}
Write-Output "Took $([math]::Round(((Get-Date) - $started).TotalMinutes, 1)) minutes. At most $most of $Copies copies ran at once. Recorded in $Out."
if ($problem) { Write-Output $problem }
if ($bad) { Write-Output "Not finished: copy $($bad -join ', ')." }
if ($missing) { Write-Output "No log from this session: $($missing -join ', '). report.py can't judge shouts without one." }
if ($problem -or $bad) { exit 1 }
exit 0
