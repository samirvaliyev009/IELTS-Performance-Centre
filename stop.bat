@echo off
setlocal
cd /d "%~dp0"
call "%~dp0scripts\run.bat" stop
if errorlevel 1 pause
timeout /t 4 >nul
