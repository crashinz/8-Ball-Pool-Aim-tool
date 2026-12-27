@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build-windows.ps1"
if errorlevel 1 (
    echo Build failed. See the message above.
) else (
    echo Ready! Double-click "Start Aim Tool.cmd" to open the app.
)
pause
