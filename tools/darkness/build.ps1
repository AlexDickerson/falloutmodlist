[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$XEdit,
    [Parameter(Mandatory)][string]$Data,
    [Parameter(Mandatory)][string]$Plugins,
    [Parameter(Mandatory)][string]$Tools,
    [Parameter(Mandatory)][string]$Work
)
$ErrorActionPreference = 'Stop'
$scripts = Join-Path (Split-Path -Parent $XEdit) 'Edit Scripts'
$pas = Join-Path $scripts 'IronManDarkness.pas'
$esp = Join-Path $scripts 'IronManDarkness.esp'
$report = Join-Path $scripts 'report.txt'
$table = Join-Path $scripts 'strength.ini'
$helper = Join-Path $scripts 'ClaudeMasters.pas'
foreach ($item in @($Work,$pas,$esp,$report,$table,$helper,(Join-Path $Data 'IronManDarkness.esp'))) {
    if (Test-Path -LiteralPath $item) { throw "Expected fresh workspace at $item" }
}
New-Item -ItemType Directory -Path $Work | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'IronManDarkness.pas') -Destination $pas
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'strength.ini') -Destination $table
Copy-Item -LiteralPath (Join-Path $Tools 'ClaudeMasters.pas') -Destination $helper
& (Join-Path $Tools 'Run-xEdit.ps1') -XEdit $XEdit -Script $pas -Data $Data `
    -Plugins $Plugins -Temp (Join-Path $Work 'Temp') -Backup (Join-Path $Work 'Backup') `
    -Report $report -Log (Join-Path $Work 'run.log') -TimeoutSec 1200 -NoBuildRefs
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $report)) { throw 'Runner failed' }
$lines = Get-Content -LiteralPath $report
if ($lines[-1] -ne 'DONE' -or $lines[-2] -ne 'RESULT: OK' -or ($lines -match 'FAIL:') -or
    (Get-Item -LiteralPath $esp).Length -le 24) { throw 'Reject this build' }
Copy-Item -LiteralPath $esp,$report,$table -Destination $Work
