@echo off
rem Runs UI Match without PATH changes: ui-match\ui-match.bat serve
"%LOCALAPPDATA%\ui-match\env\Scripts\python.exe" -m ui_match %*
