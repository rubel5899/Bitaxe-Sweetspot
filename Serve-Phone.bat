@echo off
setlocal
title Bitaxe Sweetspot - Phone Dashboard
cd /d "%~dp0"

set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
    where py >nul 2>nul && set "PY=py"
)

if not defined PY (
    echo.
    echo  Python was not found on this PC.
    echo.
    echo  Install Python 3 from https://www.python.org/downloads/
    echo  and tick "Add python.exe to PATH" during setup.
    echo.
    pause
    exit /b 1
)

echo.
echo  Serving the newest live report to your phone.
echo  This does NOT start a sweep and does NOT touch the miner.
echo.
%PY% "%~dp0sweetspot_combined.py" --serve %*

echo.
echo  Phone dashboard stopped.
pause
