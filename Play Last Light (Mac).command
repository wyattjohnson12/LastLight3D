#!/bin/bash
# Double-click me to play Last Light. Checks for updates first.
# (The first time, macOS blocks it: System Settings -> Privacy & Security -> Open Anyway.)
cd "$(dirname "$0")"
# Python 3.10 - 3.13 (the 3D engine doesn't run on 3.14+ yet); 3.13 first
for py in python3.13 /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 /opt/homebrew/bin/python3.13 \
          /usr/local/bin/python3.13 python3.12 python3.11 python3.10 python3 /usr/local/bin/python3 \
          /opt/homebrew/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 13) else 1)' 2>/dev/null; then
    exec "$py" play.py "$@"
  fi
done
echo "Last Light needs Python 3.13, and this Mac doesn't have it yet."
echo "(Python 3.14 and newer don't work with the game's 3D engine yet.)"
echo "Downloading the Python 3.13 installer: open it from your Downloads, click through it,"
echo "then double-click Play Last Light (Mac) again."
open "https://www.python.org/ftp/python/3.13.17/python-3.13.17-macos11.pkg"
read -p "Press ENTER to close this window."
