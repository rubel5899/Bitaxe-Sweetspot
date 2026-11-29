@echo off
setlocal EnableDelayedExpansion
title Bitaxe Sweetspot Finder - Multiple Miners
color 0A

echo.
echo  ============================================================
echo       BITAXE SWEETSPOT FINDER  -  MULTIPLE MINERS
echo  ============================================================
echo.
echo  Enter IPs separated by commas.
echo  Example: 192.168.0.154,192.168.0.155
echo.
set /p IPS=  IPs: 
if "%IPS%"=="" (
    pause
    exit /b 1
)

if exist "%~dp0Bitaxe-Sweetspot.exe" (
    set "RUNNER=%~dp0Bitaxe-Sweetspot.exe"
) else (
    set "PY="
    where python >nul 2>nul && set "PY=python"
    if not defined PY (
        where py >nul 2>nul && set "PY=py"
    )
    if not defined PY (
        echo.
        echo  Neither Bitaxe-Sweetspot.exe nor Python was found.
        echo.
        pause
        exit /b 1
    )
    set "RUNNER=%PY% "%~dp0sweetspot_combined.py""
)

for %%A in (%IPS%) do (
    set "M=%%A"
    set "M=!M: =!"
    start "Bitaxe !M!" cmd /k "cd /d "%~dp0" && %RUNNER% --ip !M!"
    timeout /t 2 >nul
)

echo.
echo  Launched miners: %IPS%
echo  One window per miner. Each will ask for sweep settings.
timeout /t 3 >nul