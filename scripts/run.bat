@echo off
rem Finds Python 3.11 or newer and runs scripts\manage.py with the given command.
setlocal
set "PY="
for %%V in (3.13 3.12 3.14 3.11) do if not defined PY call :try py -%%V
if not defined PY call :try python
if not defined PY call :try "%LocalAppData%\Programs\Python\Python313\python.exe"
if not defined PY call :try "%ProgramFiles%\Python313\python.exe"
if defined PY goto run

echo Python 3.11 or newer was not found on this computer.
where winget >nul 2>nul
if errorlevel 1 goto manual
echo It can be installed now with the Windows package manager.
choice /C YN /M "Install Python 3.13"
if errorlevel 2 goto manual
winget install --exact --id Python.Python.3.13 --scope user --accept-package-agreements --accept-source-agreements
call :try "%LocalAppData%\Programs\Python\Python313\python.exe"
if not defined PY call :try py -3.13
if defined PY goto run

:manual
echo.
echo Please install Python 3.13 (64-bit) from https://www.python.org/downloads/windows/
echo and then run this file again.
exit /b 1

:run
%PY% "%~dp0manage.py" %*
exit /b %errorlevel%

:try
%* -c "import sys; sys.exit(sys.version_info[:2] < (3, 11))" >nul 2>nul
if %errorlevel%==0 set PY=%*
exit /b 0
