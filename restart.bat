@echo off
setlocal
cd /d "%~dp0"
call "%~dp0scripts\run.bat" restart %*
if errorlevel 1 (
  echo.
  pause
  exit /b 1
)
if not "%~1"=="--no-browser" timeout /t 6 >nul
