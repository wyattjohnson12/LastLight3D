"""
tools/build_itch.py - build the itch.io version of Last Light for THIS computer (Mac here; Windows is built
by GitHub Actions, see .github/workflows/itch-build.yml - or run this on a Windows PC).

    python3 tools/build_itch.py            build into dist/itch/<platform>/
    python3 tools/build_itch.py --push     ...then upload it to itch with butler (needs `butler login` once)

Uses its own Python environment in build/venv (your normal Python isn't touched). Players need nothing
installed: the app carries Python and every package inside it.
"""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITCH = os.environ.get("ITCH_TARGET", "")          # e.g. yourname/last-light  (set when the itch page exists)
PLAT = "mac" if sys.platform == "darwin" else "windows" if os.name == "nt" else "linux"
# Where the build goes. On a Mac NOT inside Documents / Desktop: iCloud tags files there, and a tagged app
# can't be signed (and an unsigned app won't start on Apple Silicon Macs).
OUT_BASE = os.environ.get("ITCH_OUT") or (os.path.expanduser("~/Library/Caches/LastLight-itch") if PLAT == "mac"
                                          else os.path.join(ROOT, "dist", "itch"))


def run(*cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=ROOT, **kw)


def venv_python():
    v = os.path.join(ROOT, "build", "venv")
    py = os.path.join(v, "Scripts", "python.exe") if os.name == "nt" else os.path.join(v, "bin", "python")
    if not os.path.exists(py):
        run(sys.executable, "-m", "venv", v)
    return py


def main():
    py = venv_python()
    sys.path.insert(0, ROOT)
    import play                                    # the same package choice as the launcher (3.14+ aware)
    if play.missing(py):
        assert play.install(py), "couldn't install the game's packages"
    run(py, "-m", "pip", "install", "-q", "--disable-pip-version-check", "pyinstaller", "certifi")
    out = os.path.join(OUT_BASE, PLAT)
    shutil.rmtree(out, ignore_errors=True)
    run(py, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", out,
        "--workpath", os.path.join(OUT_BASE, "work"), "lastlight.spec")
    if PLAT == "mac":
        shutil.rmtree(os.path.join(out, "Last Light"), ignore_errors=True)   # the .app is all players need
        app = os.path.join(out, "Last Light.app")
        run("xattr", "-cr", app)
        run("codesign", "-s", "-", "--force", "--deep", app)      # free "ad-hoc" signature: needed to start
        run("codesign", "--verify", "--deep", "--strict", app)    # on Apple Silicon (not Apple-notarized)
    smoke = os.path.join(OUT_BASE, "smoke.png")
    exe = os.path.join(out, "Last Light.app", "Contents", "MacOS", "Last Light") if PLAT == "mac" else \
        os.path.join(out, "Last Light", "Last Light.exe" if os.name == "nt" else "Last Light")
    if os.path.exists(smoke):
        os.remove(smoke)
    if "--no-smoke" not in sys.argv:               # start the built game, let it make a world, save a picture
        for _ in range(2):          # (the very first start of a freshly signed app can be slow on a Mac)
            subprocess.call([exe], env=dict(os.environ, LASTLIGHT_SMOKE=smoke), timeout=120)
            if os.path.exists(smoke):
                break
        if not os.path.exists(smoke):
            sys.exit("The built game didn't start properly (no smoke-test picture).")
        print("Smoke test OK - picture of the built game:", smoke)
    print("\nBuilt:", out)
    if "--push" in sys.argv:
        if not ITCH:
            sys.exit("Set ITCH_TARGET=yourname/last-light first.")
        ver = json.load(open(os.path.join(ROOT, "version.json")))["version"]
        run("butler", "push", out, f"{ITCH}:{PLAT}", "--userversion", ver)


if __name__ == "__main__":
    main()
