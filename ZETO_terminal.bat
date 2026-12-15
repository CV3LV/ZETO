@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title ZETO Terminal Launcher
mode con: cols=102 lines=36 2>nul
set "PYTHONUTF8=1"
set "PY_CMD="

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -c "import sys" >nul 2>nul
    if %errorlevel%==0 set "PY_CMD=py -3"
)

if not defined PY_CMD (
    where python >nul 2>nul
    if %errorlevel%==0 set "PY_CMD=python"
)

if not defined PY_CMD (
    echo [ERROR] Python 3 not found. Install Python 3 from https://www.python.org/downloads/
    pause
    exit /b 1
)

if "%~1"=="" (
    %PY_CMD% "%~dp0zeto.py" --cli
) else (
    %PY_CMD% "%~dp0zeto.py" %*
)

if errorlevel 1 (
    echo.
    pause
)
endlocal
