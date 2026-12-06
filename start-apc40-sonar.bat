@echo off
rem Single point of startup for the APC40 <-> Cakewalk integration.
rem Double-click to start, or pass arguments through, e.g.:
rem   start-apc40-sonar.bat --monitor
rem   start-apc40-sonar.bat --list-ports
rem   start-apc40-sonar.bat --lightshow
rem
rem First run: creates .env from .env.example and installs dependencies (uv sync).
rem Afterwards it only syncs when the environment is missing, then lists MIDI ports
rem and launches the app. Stop with Ctrl+C.

title apc40sonar

setlocal enabledelayedexpansion
cd /d "%~dp0"

rem uv is often installed to %USERPROFILE%\.local\bin and is not always on PATH.
set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not exist "%UV%" set "UV=uv"

where "%UV%" >nul 2>nul
if errorlevel 1 "%UV%" --version >nul 2>nul
if errorlevel 1 (
    echo ERROR: uv was not found.
    echo Install it from https://docs.astral.sh/uv/ and run this again.
    pause
    exit /b 1
)

if not exist ".env" (
    if exist ".env.example" (
        echo Creating .env from .env.example ...
        copy /y ".env.example" ".env" >nul
        echo   Edit .env to match your loopMIDI port names if needed.
    ) else (
        echo WARNING: no .env found and no .env.example to copy from.
    )
)

if not exist ".venv" (
    echo Installing dependencies with uv sync ...
    "%UV%" sync
    if errorlevel 1 (
        echo ERROR: uv sync failed.
        pause
        exit /b 1
    )
) else (
    rem Keep dependencies current, but only when the lock file changed since the last sync.
    for %%F in (uv.lock) do set "LOCK=%%~tF"
    set "PREV="
    if exist ".venv\.last-sync" set /p PREV=<".venv\.last-sync"
    if "!PREV!" neq "!LOCK!" call :sync
)

rem loopMIDI must be running for the virtual cables to exist. Start it if it is not.
tasklist /fi "imagename eq loopMIDI.exe" 2>nul | find /i "loopMIDI.exe" >nul
if errorlevel 1 (
    if not defined LOOPMIDI_EXE set "LOOPMIDI_EXE=%ProgramFiles(x86)%\Tobias Erichsen\loopMIDI\loopMIDI.exe"
    if exist "%LOOPMIDI_EXE%" (
        echo Starting loopMIDI ^(minimized to tray^) ...
        start "" /min "%LOOPMIDI_EXE%"
        echo   Waiting for virtual MIDI cables to appear ...
        timeout /t 5 /nobreak >nul
    ) else (
        echo WARNING: loopMIDI is not running and was not found at:
        echo   %LOOPMIDI_EXE%
        echo   Set LOOPMIDI_EXE to its full path, or start loopMIDI manually.
        echo   Without it the APC40-IN / APC40-OUT cables will be missing.
    )
)

if "%~1"=="" (
    echo MIDI ports visible to the app:
    "%UV%" run apc40sonar --list-ports
    echo.
    echo Starting apc40sonar ^(Ctrl+C to stop^) ...
    echo.
)

"%UV%" run apc40sonar %*
set "RC=%ERRORLEVEL%"

echo.
echo apc40sonar has exited.
pause
exit /b %RC%

:sync
echo Syncing dependencies with uv ...
"%UV%" sync
if errorlevel 1 (
    echo ERROR: uv sync failed.
    pause
    exit /b 1
)
> ".venv\.last-sync" echo !LOCK!
exit /b 0
