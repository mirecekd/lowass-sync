@echo off
rem scripts\run-sync.cmd - one sync run: Outlook calendar -> Google calendar. Settings live in scripts\sync.local.cmd (not in git).
rem data\sync.log = output of the last run; data\history.log = one line per run (time, exit code, reason on failure).
setlocal
set "ROOT=%~dp0.."
if not exist "%~dp0sync.local.cmd" (
  echo missing %~dp0sync.local.cmd - copy sync.local.cmd.example and fill it in
  exit /b 2
)
call "%~dp0sync.local.cmd"
if not defined WEEKS set "WEEKS=0"
if not exist "%ROOT%\data" mkdir "%ROOT%\data"
cd /d "%ROOT%"
.venv\Scripts\python.exe -m lowass_sync.outlook_sync --gcal-calendar "%GCAL_CALENDAR%" --exclude "%EXCLUDE%" --restore-minimized --weeks %WEEKS% %* > data\sync.log 2>&1
set "RC=%errorlevel%"
set "WHY="
if not "%RC%"=="0" set /p WHY=<data\sync.log
echo %date% %time:~0,5% rc=%RC% %WHY% >> data\history.log
rem toast on repeated failures (2nd in a row, then every 4th); never changes the exit code
if not "%RC%"=="0" .venv\Scripts\python.exe -m lowass_sync.alert data\history.log
exit /b %RC%
