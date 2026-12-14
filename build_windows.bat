@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File ".\build_windows.ps1"
pause
