@echo off
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Patch-Menu-Maps.ps1" -Mode Restore
echo.
pause
