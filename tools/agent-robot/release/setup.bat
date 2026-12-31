@echo off
rem Installs agent-robot into the Python that runs your Robot tests. Safe to run again.
rem Another Python than the one in PATH:  setup.bat C:\path\to\venv\Scripts\python.exe
setlocal
set "HERE=%~dp0"
set "PY=%~1"
if not defined PY if defined VIRTUAL_ENV set "PY=%VIRTUAL_ENV%\Scripts\python.exe"
if not defined PY set "PY=python"
"%PY%" -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 (
  echo "%PY%" is not Python 3.11 or later. Install it, or give the path: setup.bat C:\path\to\python.exe
  goto failed
)
"%PY%" "%HERE%install.py" || goto failed
if "%~1"=="" pause
exit /b 0
:failed
echo Setup did not finish. The reason is above.
if "%~1"=="" pause
exit /b 1
