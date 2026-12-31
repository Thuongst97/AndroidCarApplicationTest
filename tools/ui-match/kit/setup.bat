@echo off
rem Installs UI Match on this PC and sets up the app repository that contains this folder. Safe to run again.
setlocal
set "HERE=%~dp0"
set "ENVDIR=%LOCALAPPDATA%\ui-match\env"
set "WHEEL="
for %%F in ("%HERE%ui_match-*.whl") do set "WHEEL=%%~fF"
if not defined WHEEL (
  echo The ui_match .whl file is missing next to setup.bat.
  goto failed
)
if exist "%ENVDIR%\Scripts\python.exe" goto install
set "PY="
for %%V in (3.13 3.12 3.11 3.14) do if not defined PY py -%%V -c "1" >nul 2>nul && set "PY=py -%%V"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3.11 or later was not found. Install it, then run this again.
  goto failed
)
echo Creating %ENVDIR%
%PY% -m venv "%ENVDIR%" || goto failed
:install
echo Installing UI Match, this takes a minute the first time
if exist "%HERE%wheels\" (
  "%ENVDIR%\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check --no-index --find-links "%HERE%wheels" --upgrade "%WHEEL%" || goto failed
) else (
  "%ENVDIR%\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check --upgrade "%WHEEL%" || goto failed
)
set "UI_MATCH_LLM=%HERE%internal_llm.py"
"%ENVDIR%\Scripts\python.exe" -m ui_match setup --repo "%HERE%.." %* || goto failed
exit /b 0
:failed
echo Setup did not finish. The reason is above.
pause
exit /b 1
