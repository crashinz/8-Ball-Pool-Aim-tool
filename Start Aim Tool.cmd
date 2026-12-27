@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0dist\8 Ball Pool Aim\8 Ball Pool Aim.exe" (
    start "" "%~dp0dist\8 Ball Pool Aim\8 Ball Pool Aim.exe"
    exit /b 0
)
echo The Windows app has not been built in this folder yet.
echo To build from source, double-click "Build Windows App.cmd".
pause
