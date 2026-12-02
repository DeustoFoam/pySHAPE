@echo off
rem pySHAPE portable: starts the browser interface and opens it in the browser.
rem Keep this window open while you use pySHAPE; close it (or press Ctrl+C) to stop.
rem Options are passed on, e.g.: start.bat --port 8100 --no-browser
cd /d "%~dp0"
set "PYSHAPE_START_COMMAND=start.bat (in %~dp0)"
"%~dp0python\python.exe" -m pyshape.web %*
if errorlevel 1 pause
