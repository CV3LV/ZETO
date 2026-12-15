@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "BOOT_EXE="
set "USE_PY_LAUNCHER=0"

if exist "%~dp0.venv\Scripts\python.exe" call :try_exe "%~dp0.venv\Scripts\python.exe"
if not defined BOOT_EXE if exist "%~dp0venv\Scripts\python.exe" call :try_exe "%~dp0venv\Scripts\python.exe"
if not defined BOOT_EXE (
    for /f "delims=" %%P in ('where python 2^>nul') do call :try_exe "%%P"
)
if not defined BOOT_EXE for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call :try_exe "%%D\python.exe"
if not defined BOOT_EXE for /d %%D in ("%ProgramFiles%\Python3*") do call :try_exe "%%D\python.exe"
if not defined BOOT_EXE for /d %%D in ("C:\Python3*") do call :try_exe "%%D\python.exe"
if not defined BOOT_EXE (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -c "import sys" >nul 2>nul
        if not errorlevel 1 set "USE_PY_LAUNCHER=1"
    )
)

if not defined BOOT_EXE if "%USE_PY_LAUNCHER%"=="0" (
    echo [ERROR] Python 3 not found. Install 64-bit Python 3 from https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist "%~dp0cache" mkdir "%~dp0cache" >nul 2>nul
set "LAUNCH_FILE=%~dp0cache\.launch_py.txt"
if exist "%LAUNCH_FILE%" del /f /q "%LAUNCH_FILE%" >nul 2>nul

if defined BOOT_EXE (
    "%BOOT_EXE%" "%~dp0zeto.py" --bootstrap-gui --out-exe "%LAUNCH_FILE%" %*
) else (
    py -3 "%~dp0zeto.py" --bootstrap-gui --out-exe "%LAUNCH_FILE%" %*
)
set "BOOT_RC=%errorlevel%"

set "LAUNCH_PY="
if exist "%LAUNCH_FILE%" (
    for /f "usebackq delims=" %%E in ("%LAUNCH_FILE%") do set "LAUNCH_PY=%%E"
    del /f /q "%LAUNCH_FILE%" >nul 2>nul
)

if not defined LAUNCH_PY (
    if defined BOOT_EXE set "LAUNCH_PY=%BOOT_EXE%"
)

set "ZETO_PY_REEXEC=1"
if defined LAUNCH_PY (
    start "" "%LAUNCH_PY%" "%~dp0zeto.py" --gui %*
) else (
    start "" pyw -3 "%~dp0zeto.py" --gui %*
)

if "%BOOT_RC%"=="2" pause
if "%BOOT_RC%"=="1" pause
exit /b 0

:try_exe
if defined BOOT_EXE exit /b 0
if not exist "%~1" exit /b 1
set "CAND=%~1"
if not "%CAND:WindowsApps=%"=="%CAND%" if "%~z1"=="0" exit /b 1
"%~1" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if not errorlevel 1 set "BOOT_EXE=%~1"
exit /b 0
