"""paths.py - where Last Light keeps your files.

  * Running from the folder (python3 play.py / main.py): saves, settings and achievements live next to the
    game, as they always have.
  * The itch.io builds (a packaged app, sys.frozen): the game's own folder may be read-only and is replaced on
    every update, so they live in your user folder instead:
      Mac      ~/Library/Application Support/Last Light
      Windows  %APPDATA%\\Last Light
      Linux    ~/.local/share/last-light
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = bool(getattr(sys, "frozen", False))


def _user_dir():
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Last Light")
    if os.name == "nt":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Last Light")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "last-light")


DATA_DIR = _user_dir() if FROZEN else HERE
if FROZEN:
    os.makedirs(DATA_DIR, exist_ok=True)
