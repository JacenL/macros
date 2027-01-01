#!/bin/zsh
# Build Macros.app and its installer disk image:
#   packaging/build.sh            -> build/dist/Macros.app, build/Macros-<version>.dmg
# Ad-hoc signed only (no Apple developer certificate): macOS asks users to
# "Open Anyway" the first time.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=./.venv/bin/python
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' macros/app/controller.py)
echo "== Macros $VERSION"
# the icon and installer art: rendered again only when the logo or the renderer changed
if [[ ! -f build/Macros.icns || ! -f packaging/icon.png || ! -f packaging/dmg_background.png \
      || packaging/make_art.py -nt build/Macros.icns || macros/app/web/common.js -nt build/Macros.icns ]]; then
  $PY packaging/make_art.py
else
  echo "art up to date"
fi
rm -rf build/dist build/work
$PY -m PyInstaller --noconfirm --clean --log-level WARN --distpath build/dist --workpath build/work packaging/macros.spec
APP=build/dist/Macros.app
xattr -cr "$APP"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"
"$APP/Contents/MacOS/Macros" --selftest
DMG="build/Macros-$VERSION.dmg"
rm -f "$DMG"
$PY -m dmgbuild -s packaging/dmg_settings.py -D app="$APP" -D here="$PWD/packaging" -D icon="$PWD/build/Macros.icns" "Macros" "$DMG"
echo "== built $APP and $DMG ($(du -h "$DMG" | cut -f1))"
