@echo off
rem For Alex: ends every test that threads have running and keeps new ones away for 10 minutes.
python "%~dp0game.py" stop-all
pause
