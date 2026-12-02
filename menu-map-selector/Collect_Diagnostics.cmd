@echo off
setlocal
set "GW_POWERSHELL=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if exist "%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe" set "GW_POWERSHELL=%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe"
"%GW_POWERSHELL%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Collect-Menu-Diagnostics.ps1"
echo.
pause
endlocal
