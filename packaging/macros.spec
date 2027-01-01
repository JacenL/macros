# PyInstaller spec for Macros.app -- build with packaging/build.sh
import os
import re

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
VERSION = re.search(r'VERSION = "([^"]+)"', open(os.path.join(ROOT, "macros", "app", "controller.py")).read()).group(1)

a = Analysis(
    [os.path.join(SPECPATH, "entry.py")],
    pathex=[ROOT],
    datas=[
        (os.path.join(ROOT, "macros", "assets"), "macros/assets"),
        (os.path.join(ROOT, "macros", "app", "web"), "macros/app/web"),
    ],
    hiddenimports=[
        "macros.sandwich.bot", "macros.army.bot", "macros.app.main", "macros.sandwich.rescue",
        "AppKit", "Foundation", "Quartz", "Vision", "WebKit", "ApplicationServices", "UserNotifications",
        "objc", "PyObjCTools.AppHelper", "anthropic",
    ],
    excludes=["tkinter", "_tkinter", "pytest", "pyflakes", "PyInstaller", "dmgbuild", "mss", "IPython",
              "matplotlib", "scipy", "pandas", "PIL"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Macros", console=False,
          argv_emulation=False, target_arch="arm64", codesign_identity=None, entitlements_file=None)
coll = COLLECT(exe, a.binaries, a.datas, name="Macros", strip=False, upx=False)
app = BUNDLE(
    coll,
    name="Macros.app",
    icon=os.path.join(ROOT, "build", "Macros.icns"),
    bundle_identifier="app.macros.Macros",
    version=VERSION,
    info_plist={
        "CFBundleName": "Macros",
        "CFBundleDisplayName": "Macros",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "15.0",
        "LSApplicationCategoryType": "public.app-category.games",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,
        "NSHumanReadableCopyright": "Fan-made macros for Roblox games.",
        "NSAppleEventsUsageDescription": "Macros brings Roblox to the front while it plays.",
    },
)
