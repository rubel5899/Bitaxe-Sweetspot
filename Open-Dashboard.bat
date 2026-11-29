@echo off
setlocal
title Open Live Report

if "%~1"=="" (
    echo.
    echo  Usage: Open-Dashboard.bat [IP_ADDRESS]
    echo  Example: Open-Dashboard.bat 192.168.0.154
    echo.
    echo  Available reports:
    dir /b LIVE_REPORT*.html 2>nul
    echo.
    pause
    exit /b 1
)

set "IP=%~1"
set "IP_SAFE=%IP:.=_%"
set "REPORT=%~dp0LIVE_REPORT_%IP_SAFE%.html"

if not exist "%REPORT%" (
    echo.
    echo  No report yet for %IP%.
    echo  Start a sweep with Run-Sweetspot.bat first.
    echo.
    pause
    exit /b 1
)

if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (
    start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" "%REPORT%"
    exit /b 0
)

if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" (
    start "" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" "%REPORT%"
    exit /b 0
)

if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" (
    start "" "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" "%REPORT%"
    exit /b 0
)

if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" (
    start "" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" "%REPORT%"
    exit /b 0
)

echo.
echo  No Chrome or Edge found - opening with Windows default.
start "" "%REPORT%"