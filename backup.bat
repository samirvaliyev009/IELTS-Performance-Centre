@echo off
setlocal
cd /d "%~dp0"
call "%~dp0scripts\run.bat" backup
echo.
pause
