@echo off
rem Runs UI Match without PATH changes: ui-match\ui-match.bat serve
set "UI_MATCH_LLM=%~dp0internal_llm.py"
"%LOCALAPPDATA%\ui-match\env\Scripts\python.exe" -m ui_match %*
