@echo off
setlocal
title Bitaxe Sweetspot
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
echo  Starting Bitaxe Sweet Spot Finder.
echo.
%PY% "%~dp0sweetspot_combined.py" %*

echo.
echo  Sweet spot finder stopped.
pause