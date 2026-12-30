@echo off
setlocal
cd /d "%~dp0"
call "%~dp0scripts\run.bat" start %*
if errorlevel 1 (
  echo.
  pause
  exit /b 1
)
if not "%~1"=="--no-browser" timeout /t 6 >nul
