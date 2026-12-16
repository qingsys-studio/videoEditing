@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if "%~1"=="" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-dist-installer.ps1"
) else (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build-dist-installer.ps1" -Version "%~1"
)
set "EXIT_CODE=%errorlevel%"
if not "%CI%"=="true" if not "%VEW_NO_PAUSE%"=="1" pause
exit /b %EXIT_CODE%
