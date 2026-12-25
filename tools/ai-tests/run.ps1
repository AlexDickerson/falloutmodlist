<#
Runs enemy AI tests in the real game, without anyone playing, and collects what was recorded.

  .\run.ps1 -Mo2 "<folder>\ModOrganizer.exe" -Plan plan.txt -Out results\<name>

It refuses to start while the game is running, and it only ever stops a game that it started itself.
Exit code 0: the game played the plan and closed. 1: anything else, with the reason.
#>
param(
    [Parameter(Mandatory)] [string] $Mo2,
    [Parameter(Mandatory)] [string] $Plan,
    [Parameter(Mandatory)] [string] $Out,
    [string] $Executable = 'F4SE',              # its name in Mod Organizer's list
    [double] $StartMinutes = 5,                    # until the game's window process exists
    [double] $QuietMinutes = 7,                    # without a new line in the recording: loading, or stuck
    [double] $ManagerSeconds = 20,                 # for the game to appear after Mod Organizer has closed
    [int] $PollSeconds = 5,
    [string[]] $Saves = @(),                    # save folders to watch; a session must not touch them
    [string] $Logs = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games\Fallout4\F4SE')
)
$ErrorActionPreference = 'Stop'

function Get-Saves {
    foreach ($place in $Saves) {
        Get-ChildItem $place -Recurse -File | ForEach-Object { "$($_.FullName)|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)" }
    }
}
# The game only takes a plan dated within the last minute, so that one left over from a killed session is ignored.
function Wait-Poll([switch] $First) {
    if (-not $First) { Start-Sleep -Seconds $PollSeconds }
    try { [IO.File]::SetLastWriteTime($planFile, (Get-Date)) } catch { }    # the game has taken it
}
function Get-Game { Get-Process -Name Fallout4 -ErrorAction Ignore }

if (Get-Game) { Write-Output 'Fallout 4 is already running, so nothing was started.'; exit 1 }
if (Test-Path $Out) { Write-Output "$Out already exists. Give each session its own folder."; exit 1 }

$savesBefore = @(Get-Saves)     # fails here, before anything starts, if a folder is wrong

$folder = Join-Path $Logs 'AITests'
$planFile = Join-Path $folder 'plan.txt'
$trace = Join-Path $folder 'trace.tsv'
New-Item -ItemType Directory -Force $folder, $Out | Out-Null
if (Test-Path $trace) { Remove-Item $trace }    # ours, and collected after each session
Copy-Item $Plan (Join-Path $Out 'plan.txt')
Copy-Item $Plan $planFile
Wait-Poll -First

$problem = $null
$started = Get-Date
try {
    $manager = Start-Process -FilePath $Mo2 -ArgumentList "`"moshortcut://:$Executable`"" -PassThru
    $game = $managerGone = $null
    while (-not $game -and ((Get-Date) - $started).TotalMinutes -lt $StartMinutes) {
        Wait-Poll
        $game = Get-Game | Select-Object -First 1
        # Mod Organizer stays open as long as the game does. It has crashed right after starting.
        if (-not $game -and $manager.HasExited) {
            if (-not $managerGone) { $managerGone = Get-Date }
            if (((Get-Date) - $managerGone).TotalSeconds -ge $ManagerSeconds) { break }
        }
    }
    if (-not $game -and $managerGone) {
        $problem = 'Mod Organizer closed or crashed before the game started.'
    } elseif (-not $game) {
        $problem = "The game didn't start within $StartMinutes minutes."
    } else {
        while (-not $game.HasExited) {
            Wait-Poll
            $last = if (Test-Path $trace) { (Get-Item $trace).LastWriteTime } else { $game.StartTime }
            if ($last -lt $game.StartTime) { $last = $game.StartTime }
            if (-not $game.HasExited -and ((Get-Date) - $last).TotalMinutes -gt $QuietMinutes) {
                $game | Stop-Process -Force
                $problem = "Nothing was recorded for $QuietMinutes minutes, so the game was stopped."
                break
            }
        }
    }
} finally {
    # Never leave a plan behind: the next normal start would play it.
    if (Test-Path $planFile) { Remove-Item $planFile; if (-not $problem) { $problem = "The game never took the plan. Is AITestRunner on?" } }
}

foreach ($name in 'AITests\trace.tsv', 'EnemyAwareness.log', 'AITestRunner.log') {
    $file = Join-Path $Logs $name
    if ((Test-Path $file) -and (Get-Item $file).LastWriteTime -ge $started) { Copy-Item $file $Out }
}
$copy = Join-Path $Out 'trace.tsv'
if (-not $problem) {
    if (-not (Test-Path $copy)) { $problem = 'The game closed without recording anything.' }
    elseif (-not (Select-String -Path $copy -Pattern "^suite\tfinished" -Quiet)) { $problem = 'The game closed before the plan was finished.' }
}
$savesAfter = @(Get-Saves)
$touched = @(@($savesBefore | Where-Object { $_ -notin $savesAfter }) + @($savesAfter | Where-Object { $_ -notin $savesBefore }) |
    ForEach-Object { $_.Split('|')[0] } | Sort-Object -Unique)
if ($touched) { $problem = "$problem Save files were added, changed or removed: $($touched -join ', ')".Trim() }
Write-Output "Took $([math]::Round(((Get-Date) - $started).TotalMinutes, 1)) minutes. Recorded in $Out."
if ($problem) { Write-Output $problem; exit 1 }
exit 0
