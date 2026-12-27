# Copies the view to a folder of its own, makes the two firewall files there, and starts it now and at every sign-in.
# No admin needed. Run it again after a change or after Python moved.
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

if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { Stop-ScheduledTask -TaskName $name }
Copy-Item (Join-Path $PSScriptRoot 'couch_view.py') $app -Force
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
