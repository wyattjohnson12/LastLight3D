# PyInstaller recipe for the itch.io builds (no Python needed to play). Build with: python3 tools/build_itch.py
# A folder app ("onedir"): starts fast. On a Mac it's wrapped into "Last Light.app".
import glob
import os
import sys

HERE = os.path.abspath(SPECPATH)
sys.path.insert(0, HERE)
SKIP = {"play"}          # (the launcher: itch builds update through itch)
# every game module (biomes.py loads its plug-ins by name, so the packager can't find those by itself)
mods = sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(HERE, "*.py")))
hidden = [m for m in mods if not m.startswith("test_") and m not in SKIP]

a = Analysis(
    [os.path.join(HERE, "main.py")],
    pathex=[HERE],
    datas=[(os.path.join(HERE, "assets"), "assets"), (os.path.join(HERE, "version.json"), ".")],
    hiddenimports=hidden,
    excludes=["tkinter", "test", "unittest", "pytest"],
)
pyz = PYZ(a.pure)
ICON = os.path.join(HERE, "assets", "icon", "icon.icns" if sys.platform == "darwin" else "icon.ico")
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Last Light", console=False,
          argv_emulation=False, upx=False, icon=ICON)
coll = COLLECT(exe, a.binaries, a.datas, name="Last Light", upx=False)
if sys.platform == "darwin":
    app = BUNDLE(coll, name="Last Light.app", bundle_identifier="io.itch.lastlight", icon=ICON,
                 info_plist={"CFBundleShortVersionString": __import__("json").load(
                     open(os.path.join(HERE, "version.json")))["version"],
                     "NSHighResolutionCapable": True})
