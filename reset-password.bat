@echo off
setlocal
cd /d "%~dp0"
call "%~dp0scripts\run.bat" reset-password
echo.
pause
