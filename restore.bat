@echo off
setlocal
cd /d "%~dp0"
call "%~dp0scripts\run.bat" restore %1
echo.
pause
