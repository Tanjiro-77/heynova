#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="2.0.0"
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt pyinstaller
python3 scripts/build_exe.py

BUNDLE_DIR="dist/HeyNova"
if [ ! -f "$BUNDLE_DIR/HeyNova" ]; then
  echo "ERROR: Missing $BUNDLE_DIR/HeyNova" >&2
  exit 1
fi

mkdir -p dist/releases

# 1. Build Debian/Ubuntu .deb package
DEB_ROOT="dist/deb_pkg"
rm -rf "$DEB_ROOT"
mkdir -p "$DEB_ROOT/DEBIAN" "$DEB_ROOT/opt/heynova" "$DEB_ROOT/usr/bin" \
         "$DEB_ROOT/usr/share/applications" "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps"

cp -a "$BUNDLE_DIR/." "$DEB_ROOT/opt/heynova/"
cp -f assets/logo.png "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps/heynova.png"

cat > "$DEB_ROOT/usr/bin/heynova" <<'EOF'
#!/usr/bin/env bash
exec /opt/heynova/HeyNova "$@"
EOF
chmod 755 "$DEB_ROOT/usr/bin/heynova"

cat > "$DEB_ROOT/usr/share/applications/heynova.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=HeyNova
Comment=Ambient AI Desktop Companion & Voice Assistant
Exec=/usr/bin/heynova
Icon=heynova
Terminal=false
Categories=Utility;AudioVideo;
EOF

cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: heynova
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: Arnav Khari
Description: Expressive multilingual desktop AI companion & Dynamic Notch assistant
EOF

dpkg-deb --build "$DEB_ROOT" "dist/releases/heynova_${VERSION}_amd64.deb"
rm -rf "$DEB_ROOT"
echo "Created dist/releases/heynova_${VERSION}_amd64.deb"

# 2. Build universal Linux AppImage
APPDIR="dist/HeyNova.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a "$BUNDLE_DIR/." "$APPDIR/usr/bin/"
cp -f assets/logo.png "$APPDIR/heynova.png"
cp -f assets/logo.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/heynova.png"

cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/HeyNova" "$@"
EOF
chmod +x "$APPDIR/AppRun"

cat > "$APPDIR/heynova.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=HeyNova
Exec=HeyNova
Icon=heynova
Categories=Utility;
EOF

if ! command -v appimagetool >/dev/null 2>&1; then
  curl -fsSL -o /tmp/appimagetool "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
  chmod +x /tmp/appimagetool
  APPIMAGETOOL="/tmp/appimagetool"
else
  APPIMAGETOOL="appimagetool"
fi

ARCH=x86_64 "$APPIMAGETOOL" --appimage-extract-and-run "$APPDIR" "dist/releases/HeyNova-${VERSION}-Linux-x86_64.AppImage"
rm -rf "$APPDIR"
echo "Created dist/releases/HeyNova-${VERSION}-Linux-x86_64.AppImage"
