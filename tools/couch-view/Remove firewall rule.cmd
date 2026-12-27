@echo off
rem Takes the couch view off the home network again. Asks for admin.
net session >nul 2>&1 && goto :elevated
powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0'"
exit /b
:elevated
netsh advfirewall firewall delete rule name="Fallout couch view"
rem Restarted, the view listens on this PC only.
schtasks /End /TN "Fallout couch view" >nul 2>&1
timeout /t 2 /nobreak >nul
schtasks /Run /TN "Fallout couch view"
pause
