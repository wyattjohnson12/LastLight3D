"""
selfupdate.py - the itch.io builds update themselves (the apps that carry their own Python: paths.FROZEN).

The launcher version (python3 play.py) already updates itself from GitHub. The packaged apps can't use that,
so instead, when a newer version is out (updates.Checker), the title screen offers "U: update now":

  1. download this computer's build of the new version from the GitHub release page
     https://github.com/<repo>/releases/download/v<version>/LastLight-Mac.zip  (or -Windows.zip)
     (tools/release.py puts every itch release there too)
  2. unpack it next to the game (same drive - a flash drive works) and check it really is that version
  3. quit, and let a tiny script swap the new files in once the game has closed, then start it again

Your saves are never in the game's folder (paths.py keeps them in your user folder), so nothing is lost.
Anything going wrong (offline, a locked-down school PC, a full drive) just leaves the version you have.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.request
import zipfile

import paths
import updates

# the release file for this computer
ASSET = "LastLight-Mac.zip" if sys.platform == "darwin" else "LastLight-Windows.zip" if os.name == "nt" else None
STAGE = ".lastlight-update"      # the folder next to the game the new version is unpacked into


def asset_url(version):
    return f"https://github.com/{updates.REPO}/releases/download/v{version}/{ASSET}"


def install_target():
    """What gets replaced: the Mac's "Last Light.app", or Windows' "Last Light" folder (holding the .exe).
    None when this isn't a packaged build (or this computer isn't supported)."""
    if not paths.FROZEN or not ASSET:
        return None
    exe = os.path.abspath(sys.executable)
    if sys.platform == "darwin":       # .../Last Light.app/Contents/MacOS/Last Light
        app = os.path.dirname(os.path.dirname(os.path.dirname(exe)))
        return app if app.endswith(".app") else None
    return os.path.dirname(exe)


def writable(folder):
    """Can we put files here? (A school PC's Program Files, or a read-only disk image, can't be.)"""
    try:
        probe = os.path.join(folder, ".lastlight-write-test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def available():
    """Is updating in place possible here at all?"""
    target = install_target()
    return bool(target) and writable(os.path.dirname(target))


def _open(url, timeout):
    err = None
    for ctx in updates._contexts():            # (the same SSL fallbacks as the version check)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "LastLight-updater"})
            return urllib.request.urlopen(req, timeout=timeout, context=ctx)
        except Exception as e:      # noqa: BLE001 - try the next SSL setup
            err = e
    raise err


def unpacked_version(folder):
    """The version.json inside an unpacked build (Mac app or Windows folder), or None."""
    for root, _dirs, files in os.walk(folder):
        if "version.json" in files:
            try:
                with open(os.path.join(root, "version.json"), encoding="utf-8") as f:
                    return json.load(f).get("version")
            except (OSError, ValueError):
                return None
    return None


class Updater:
    """Downloads and unpacks a new version in the background. Watch .state:
    "downloading" (with .progress 0..1) -> "ready" (call .apply() and quit) or "failed" (.error says why)."""

    def __init__(self, version, url=None):
        self.version = str(version)
        self.url = url or asset_url(self.version)
        self.target = install_target()
        self.stage = os.path.join(os.path.dirname(self.target), STAGE) if self.target else None
        self.state, self.progress, self.error = "downloading", 0.0, ""
        self.new_path = None
        threading.Thread(target=self._run, daemon=True).start()

    def fail(self, why):
        self.state, self.error = "failed", why
        if self.stage:
            shutil.rmtree(self.stage, ignore_errors=True)

    def _run(self):
        try:
            if not self.target:
                return self.fail("only the itch.io version can update itself")
            shutil.rmtree(self.stage, ignore_errors=True)
            os.makedirs(self.stage)
            zpath = os.path.join(self.stage, ASSET)
            with _open(self.url, 20) as r, open(zpath, "wb") as out:
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                while True:
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    got += len(chunk)
                    if total:
                        self.progress = min(0.99, got / total)
            new = os.path.join(self.stage, "new")
            if sys.platform == "darwin":       # ditto keeps the app's links and permissions (zipfile doesn't)
                subprocess.check_call(["ditto", "-x", "-k", zpath, new])
            else:
                with zipfile.ZipFile(zpath) as z:
                    z.extractall(new)
            os.remove(zpath)
            name = os.path.basename(self.target)
            self.new_path = os.path.join(new, name)
            if not os.path.exists(self.new_path):
                return self.fail("the download didn't hold the game")
            if unpacked_version(self.new_path) != self.version:
                return self.fail("the download wasn't the version it should be")
            self.progress, self.state = 1.0, "ready"
        except Exception as e:      # noqa: BLE001 - anything at all: keep the version we have
            self.fail(f"{type(e).__name__}: {e}"[:120])

    def apply(self, restart=True):
        """Start the swap-in script (it waits for this game to close), then the caller quits. restart=False:
        just swap it in (the player closed the game); it starts as the new version next time."""
        if self.state != "ready":
            return
        self.state = "applying"
        pid = os.getpid()
        if sys.platform == "darwin":
            script = os.path.join(self.stage, "swap.sh")
            with open(script, "w") as f:
                go = f'open "{self.target}"' if restart else ":"
                f.write(MAC_SWAP.format(pid=pid, app=self.target, new=self.new_path, stage=self.stage, go=go))
            subprocess.Popen(["/bin/sh", script], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            script = os.path.join(self.stage, "swap.bat")
            with open(script, "w") as f:
                exe = os.path.join(self.target, os.path.basename(sys.executable))
                go = f'start "" "{exe}"' if restart else "rem"
                f.write(WIN_SWAP.format(pid=pid, root=self.target, new=self.new_path, stage=self.stage, go=go))
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            subprocess.Popen(["cmd", "/c", script], creationflags=flags, close_fds=True)


# Waits for the game to close, puts the new app in place (the old one is kept until the new one is in),
# then starts it.
MAC_SWAP = """#!/bin/sh
while kill -0 {pid} 2>/dev/null; do sleep 0.3; done
rm -rf "{app}.old"
mv "{app}" "{app}.old" && mv "{new}" "{app}" && rm -rf "{app}.old" || mv "{app}.old" "{app}"
xattr -dr com.apple.quarantine "{app}" 2>/dev/null
{go}
rm -rf "{stage}"
"""

# Windows can't overwrite a running program, so this waits for the game to close, then copies the new files
# over the game's folder (robocopy is on every Windows) and starts it again.
WIN_SWAP = """@echo off
:wait
tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul
if not errorlevel 1 (
  timeout /t 1 /nobreak >nul
  goto wait
)
robocopy "{new}" "{root}" /MIR /R:5 /W:1 /NFL /NDL /NJH /NJS >nul
{go}
rmdir /s /q "{stage}"
"""
