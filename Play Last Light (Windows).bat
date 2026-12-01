@echo off
rem Double-click me to play Last Light. Checks for updates first.
rem Needs Python 3.10 - 3.13 (the 3D engine doesn't run on 3.14+ yet); 3.13 first.
cd /d "%~dp0"
for %%v in (3.13 3.12 3.11 3.10) do (
  py -%%v -c "1" >nul 2>nul && (
    py -%%v play.py %*
    goto done
  )
)
python -c "import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 13) else 1)" >nul 2>nul && (
  python play.py %*
  goto done
)
echo Last Light needs Python 3.13, and this computer doesn't have it yet.
echo (Python 3.14 and newer don't work with the game's 3D engine yet.)
echo Downloading the Python 3.13 installer. Open it, TICK "Add python.exe to PATH",
echo click Install Now, then double-click Play Last Light (Windows) again.
start "" "https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe"
pause
exit /b
:done
if errorlevel 1 pause
