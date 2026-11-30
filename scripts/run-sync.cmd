@echo off
rem scripts\run-sync.cmd - one sync run: Outlook calendar -> Google calendar. Settings live in scripts\sync.local.cmd (not in git).
setlocal
set "ROOT=%~dp0.."
if not exist "%~dp0sync.local.cmd" (
  echo missing %~dp0sync.local.cmd - copy sync.local.cmd.example and fill it in
  exit /b 2
)
call "%~dp0sync.local.cmd"
if not exist "%ROOT%\data" mkdir "%ROOT%\data"
cd /d "%ROOT%"
.venv\Scripts\python.exe -m lowass_sync.outlook_sync --gcal-calendar "%GCAL_CALENDAR%" --exclude "%EXCLUDE%" --restore-minimized %* > data\sync.log 2>&1
