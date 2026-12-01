"""
tools/release.py - ship the version in version.json everywhere, in one go (run on the Mac):

    ITCH_TARGET=solitarydart/last-light python3 tools/release.py

  1. checks everything is committed and pushed (the GitHub launcher version updates from what's pushed)
  2. starts the Windows build on GitHub (.github/workflows/itch-build.yml) and builds the Mac app here
  3. uploads both to itch.io (butler)
  4. puts both on a GitHub release "v<version>" as LastLight-Mac.zip / LastLight-Windows.zip - that's where the
     itch builds download their own updates from (selfupdate.py)

Needs: gh (logged in), butler (logged in), and this Mac.
"""
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITCH = os.environ.get("ITCH_TARGET", "")
CACHE = os.path.expanduser("~/Library/Caches/LastLight-itch")
BUTLER = shutil.which("butler") or os.path.expanduser("~/.local/bin/butler")


def run(*cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=ROOT, **kw)


def out(*cmd):
    return subprocess.check_output(cmd, cwd=ROOT, text=True).strip()


def main():
    if not ITCH:
        sys.exit("Set ITCH_TARGET=yourname/last-light first.")
    info = json.load(open(os.path.join(ROOT, "version.json")))
    ver = info["version"]
    if out("git", "status", "--porcelain"):
        sys.exit("Commit everything first (git status isn't clean).")
    run("git", "fetch", "-q")
    head = out("git", "rev-parse", "HEAD")
    if head != out("git", "rev-parse", "@{u}"):
        sys.exit("Push first: GitHub doesn't have this commit yet.")

    # 1. Windows on GitHub (in the background) ...
    run("gh", "workflow", "run", "itch-build.yml")
    run_id = None
    for _ in range(30):
        time.sleep(3)
        runs = json.loads(out("gh", "run", "list", "--workflow=itch-build.yml", "--limit", "5",
                              "--json", "databaseId,headSha,status"))
        mine = [r for r in runs if r["headSha"] == head and r["status"] != "completed"]
        if mine:
            run_id = str(mine[0]["databaseId"])
            break
    if not run_id:
        sys.exit("Couldn't find the Windows build on GitHub.")
    print("Windows build:", run_id)

    # 2. ... while the Mac app is built, smoke-tested and uploaded here
    run(sys.executable, "tools/build_itch.py", "--push", env=dict(os.environ, ITCH_TARGET=ITCH))

    # 3. wait for Windows (the workflow's own Mac job isn't needed: stop it), then upload it
    while True:
        jobs = json.loads(out("gh", "run", "view", run_id, "--json", "jobs"))["jobs"]
        win = next(j for j in jobs if "windows" in j["name"])
        if win["status"] == "completed":
            break
        time.sleep(15)
    if win["conclusion"] != "success":
        sys.exit(f"The Windows build failed: https://github.com/{out('gh', 'repo', 'view', '--json', 'nameWithOwner', '-q', '.nameWithOwner')}/actions/runs/{run_id}")
    subprocess.call(["gh", "run", "cancel", run_id], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(5)
    windir = os.path.join(CACHE, "windows")
    shutil.rmtree(windir, ignore_errors=True)
    os.makedirs(windir)
    run("gh", "run", "download", run_id, "-n", "last-light-Windows", "-D", windir)
    with open(os.path.join(windir, "Last Light", "_internal", "version.json")) as f:
        got = json.load(f)["version"]
    if got != ver:
        sys.exit(f"The Windows build is version {got}, not {ver}.")
    run(BUTLER, "push", os.path.join(windir, "Last Light"), f"{ITCH}:windows", "--userversion", ver)

    # 4. the GitHub release the itch builds update from
    rel = os.path.join(CACHE, "release")
    shutil.rmtree(rel, ignore_errors=True)
    os.makedirs(rel)
    mac_zip, win_zip = os.path.join(rel, "LastLight-Mac.zip"), os.path.join(rel, "LastLight-Windows.zip")
    run("ditto", "-c", "-k", "--keepParent", os.path.join(CACHE, "mac", "Last Light.app"), mac_zip)
    shutil.make_archive(win_zip[:-4], "zip", windir, "Last Light")
    notes = "\n".join(f"- {n}" for n in info.get("notes", []))
    title = f"{ver}" + (f" - {info['name']}" if info.get("name") else "")
    if subprocess.call(["gh", "release", "view", f"v{ver}"], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        run("gh", "release", "upload", f"v{ver}", mac_zip, win_zip, "--clobber")
    else:
        run("gh", "release", "create", f"v{ver}", mac_zip, win_zip, "--title", title, "--notes", notes or title,
            "--target", head)
    print(f"\nReleased {ver}: itch (mac + windows) and GitHub release v{ver}.")


if __name__ == "__main__":
    main()
