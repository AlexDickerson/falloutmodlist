@echo off
rem Lets devices on the home network (same subnet) reach the couch view. Asks for admin.
net session >nul 2>&1 && goto :elevated
powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0'"
exit /b
:elevated
netsh advfirewall firewall delete rule name="Fallout couch view" >nul 2>&1
netsh advfirewall firewall add rule name="Fallout couch view" dir=in action=allow protocol=TCP localport=@PORT@ remoteip=localsubnet profile=any program="@PYTHONW@"
if errorlevel 1 goto :done
rem Restarted, the view sees the rule and listens to the network.
schtasks /End /TN "Fallout couch view" >nul 2>&1
timeout /t 2 /nobreak >nul
schtasks /Run /TN "Fallout couch view"
echo.
echo Done. Open the link from "Laptop link.txt" on the laptop.
:done
pause
