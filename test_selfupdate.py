"""
test_selfupdate.py - the itch builds update themselves (selfupdate.py), tested on a pretend install:

  1. a game run from the folder (not an itch build) never tries to update itself
  2. a pretend installed "Last Light.app" (version 1.0.0) downloads 9.9.9, checks it, and - once the game
     process has quit - the new app is swapped in and the download folder cleaned up
  3. a download that turns out to be the wrong version is refused (the old version is kept)
  4. the Windows swap script is filled in properly

(The real download comes from the GitHub release; here a file:// address stands in for it.)

    python3 test_selfupdate.py
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time

import selfupdate

HERE = os.path.dirname(os.path.abspath(__file__))


def make_app(parent, version):
    app = os.path.join(parent, "Last Light.app")
    os.makedirs(os.path.join(app, "Contents", "MacOS"))
    os.makedirs(os.path.join(app, "Contents", "Resources"))
    with open(os.path.join(app, "Contents", "MacOS", "Last Light"), "w") as f:
        f.write("#!/bin/sh\n")
    with open(os.path.join(app, "Contents", "Resources", "version.json"), "w") as f:
        json.dump({"version": version}, f)
    return app


def version_of(app):
    with open(os.path.join(app, "Contents", "Resources", "version.json")) as f:
        return json.load(f)["version"]


# runs in a separate process that plays "the game": updates, then quits (so the swap can happen)
CHILD = textwrap.dedent('''
    import sys, time
    sys.path.insert(0, {here!r})
    import paths, selfupdate
    paths.FROZEN = True
    sys.executable = {exe!r}
    selfupdate.ASSET = "LastLight-Mac.zip"
    u = selfupdate.Updater({want!r}, url={url!r})
    for _ in range(200):
        if u.state != "downloading":
            break
        time.sleep(0.05)
    print("STATE", u.state, u.error)
    if u.state == "ready":
        u.apply(restart=False)
''')


def try_update(tmp, zip_version, want):
    install = os.path.join(tmp, "install")
    os.makedirs(install)
    app = make_app(install, "1.0.0")
    src = os.path.join(tmp, "src")
    os.makedirs(src)
    make_app(src, zip_version)
    zpath = os.path.join(tmp, "LastLight-Mac.zip")
    subprocess.check_call(["ditto", "-c", "-k", "--keepParent", os.path.join(src, "Last Light.app"), zpath])
    exe = os.path.join(app, "Contents", "MacOS", "Last Light")
    code = CHILD.format(here=HERE, exe=exe, want=want, url="file://" + zpath)
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    state = next((ln for ln in result.stdout.splitlines() if ln.startswith("STATE")), result.stderr[-300:])
    return app, install, state


def main_test():
    # 1. not an itch build: nothing to replace
    assert selfupdate.install_target() is None and not selfupdate.available()
    print("1. a game run from its folder doesn't update itself (the launcher does that)")

    if sys.platform != "darwin":
        print("(2-3 use the Mac's ditto: skipped on this computer)")
    else:
        # 2. a good update: downloaded, checked, swapped in after the game quits
        with tempfile.TemporaryDirectory() as tmp:
            app, install, state = try_update(tmp, "9.9.9", "9.9.9")
            assert state.startswith("STATE ready"), state
            for _ in range(100):           # the swap script waits for the game process to end
                if version_of(app) == "9.9.9" and not os.path.exists(os.path.join(install, selfupdate.STAGE)):
                    break
                time.sleep(0.1)
            assert version_of(app) == "9.9.9", "the new app is in place"
            assert not os.path.exists(app + ".old"), "the old one is gone"
            assert not os.path.exists(os.path.join(install, selfupdate.STAGE)), "the download is cleaned up"
            print("2. 1.0.0 -> 9.9.9: downloaded, checked, swapped in once the game quit, cleaned up")

        # 3. the wrong version in the download: refused, the old one stays
        with tempfile.TemporaryDirectory() as tmp:
            app, install, state = try_update(tmp, "9.9.8", "9.9.9")
            assert state.startswith("STATE failed") and "version" in state, state
            time.sleep(1)
            assert version_of(app) == "1.0.0"
            assert not os.path.exists(os.path.join(install, selfupdate.STAGE))
            print("3. a download of the wrong version is refused; 1.0.0 stays")

    # 4. the Windows script fills in without leftovers
    bat = selfupdate.WIN_SWAP.format(pid=123, root=r"E:\Last Light", new=r"E:\.lastlight-update\new\Last Light",
                                     stage=r"E:\.lastlight-update", go='start "" "E:\\Last Light\\Last Light.exe"')
    assert "{" not in bat and 'PID eq 123' in bat and "robocopy" in bat and "Last Light.exe" in bat
    assert selfupdate.asset_url("2.4.0").endswith("/releases/download/v2.4.0/" + (selfupdate.ASSET or ""))
    print("4. the Windows swap script and the download address are right")
    print("ALL SELF-UPDATE TESTS PASSED")


if __name__ == "__main__":
    main_test()
