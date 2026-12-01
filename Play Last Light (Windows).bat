@echo off
rem Double-click me to play Last Light. Checks for updates first.
cd /d "%~dp0"
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && (
  py -3 play.py %*
  goto done
)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && (
  python play.py %*
  goto done
)
echo Last Light needs Python 3.10 or newer, and this computer doesn't have it yet.
echo Opening the Python download page. Install it - TICK "Add python.exe to PATH" - then
echo double-click Play Last Light (Windows) again.
start "" "https://www.python.org/downloads/windows/"
pause
exit /b
:done
if errorlevel 1 pause
