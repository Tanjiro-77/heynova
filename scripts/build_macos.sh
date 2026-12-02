#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="2.0.0"
ARCH="$(uname -m)"
if [ "$ARCH" = "arm64" ]; then
  DMG_NAME="HeyNova-${VERSION}-macOS-AppleSilicon.dmg"
else
  DMG_NAME="HeyNova-${VERSION}-macOS-Intel.dmg"
fi

python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt pyinstaller
python3 scripts/build_exe.py

APP_PATH="dist/HeyNova/HeyNova.app"
if [ ! -d "$APP_PATH" ]; then
  echo "ERROR: Missing $APP_PATH" >&2
  exit 1
fi

STAGE="dist/dmg_stage"
rm -rf "$STAGE"
mkdir -p "$STAGE" dist/releases
cp -R "$APP_PATH" "$STAGE/HeyNova.app"
ln -s /Applications "$STAGE/Applications"

hdiutil create -volname "HeyNova $VERSION" -srcfolder "$STAGE" -ov -format UDZO "dist/releases/$DMG_NAME"
rm -rf "$STAGE"
echo "Created dist/releases/$DMG_NAME"
