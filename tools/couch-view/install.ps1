# Copies the view to a folder of its own, builds the capture helper, makes the two firewall files there,
# and starts it now and at every sign-in. No admin needed. Needs Visual Studio's C++ tools and a Windows SDK.
# Run it again after a change or after Python moved.
#   install.ps1 -To "<Stream Work>\Couch View" -Slots "<the slot tool's folder>"
param(
    [Parameter(Mandatory)][string]$To,
    [Parameter(Mandatory)][string]$Slots,
    [string]$Python = (& py -3 -c 'import sys; print(sys.executable)'),
    [int]$Port = 8765
)
$ErrorActionPreference = 'Stop'
$name = 'Fallout couch view'
$app = Join-Path $To 'app'
$pythonw = Join-Path (Split-Path $Python) 'pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "No pythonw.exe next to $Python" }
New-Item -ItemType Directory -Force $app | Out-Null

# The helper is built before anything is stopped, so a failed build leaves the running view as it was.
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw "Visual Studio with the C++ tools wasn't found" }
$build = Join-Path ([IO.Path]::GetTempPath()) "couch-view-build-$PID"
New-Item -ItemType Directory -Force $build | Out-Null
Set-Content (Join-Path $build 'build.cmd') -Encoding oem -Value @(
    '@echo off'
    "call `"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul || exit /b 1"
    "cl /nologo /O2 /EHsc /std:c++20 /MT `"$PSScriptRoot\couch_capture.cpp`" /Fe:couch_capture.exe windowsapp.lib d3d11.lib windowscodecs.lib ole32.lib user32.lib"
)
Push-Location $build
try { cmd /c .\build.cmd; if ($LASTEXITCODE) { throw "The capture helper didn't build" } } finally { Pop-Location }

if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { Stop-ScheduledTask -TaskName $name }
Start-Sleep -Seconds 2    # a running helper ends with the view and lets go of its file
Copy-Item (Join-Path $PSScriptRoot 'couch_view.py'), (Join-Path $PSScriptRoot 'server_copies.py'), (Join-Path $build 'couch_capture.exe') $app -Force
Remove-Item $build -Recurse -Force
foreach ($file in 'Add firewall rule.cmd', 'Remove firewall rule.cmd') {
    $text = (Get-Content (Join-Path $PSScriptRoot $file) -Raw).Replace('@PYTHONW@', $pythonw).Replace('@PORT@', "$Port")
    $text = $text -replace "`r?`n", "`r`n"
    [IO.File]::WriteAllText((Join-Path $To $file), $text, [Text.Encoding]::Default)
}

$script = Join-Path $app 'couch_view.py'
$action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$script`" --slots `"$Slots`" --data `"$app`" --port $Port" -WorkingDirectory $app
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit 0 -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $name

$links = & $Python $script --data $app --port $Port --url
@('Open one of these on the laptop (same home network). The first uses the computer name, the second its address, which can change.',
  'Keep the link to yourself: whoever has it can see the test copies.', '') + $links | Set-Content (Join-Path $To 'Laptop link.txt')
"Installed in $To. The links are in 'Laptop link.txt'."
