@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
if not defined LOCALAPPDATA (
  echo WinTab needs the current user's LOCALAPPDATA folder. 1>&2
  exit /b 1
)
if not defined SystemRoot exit /b 1
set "WT=%LOCALAPPDATA%\WinTabVisualTests\runtime\py31411"
set "MODE=serve"
if /i "%~1"=="listen" set "MODE=listen"
if /i "%~1"=="draft" set "MODE=draft"
set "WT_TARGET=%~2"
if /i "%~1"=="check" set "MODE=check"
if /i "%~1"=="offline" set "MODE=offline"
if exist "%WT%\ready" if exist "%WT%\python.exe" goto run
if "%MODE%"=="offline" (
  echo WinTab is not set up. Run wintab.cmd check once with internet access. 1>&2
  exit /b 2
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File ".\prepare.ps1" <nul 1>&2
if errorlevel 1 exit /b 1
:run
"%WT%\python.exe" -B -X utf8 ".\start.py" "%MODE%"
exit /b %errorlevel%
