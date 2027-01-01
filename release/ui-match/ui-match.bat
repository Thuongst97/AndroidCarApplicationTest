@echo off
rem Double-click to open the web app. With a command it runs that: ui-match\ui-match.bat --help
setlocal
set "UI_MATCH_LLM=%~dp0internal_llm.py"
set "PY=%LOCALAPPDATA%\ui-match\env\Scripts\python.exe"
if not exist "%PY%" (
  echo UI Match is not installed on this PC yet. Run setup.bat in this folder first.
  pause
  exit /b 1
)
"%PY%" -m ui_match %*
set "CODE=%ERRORLEVEL%"
rem A double click has no command: keep the window open when something went wrong.
if "%~1"=="" if not "%CODE%"=="0" pause
exit /b %CODE%
