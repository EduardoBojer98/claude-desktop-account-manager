#!/usr/bin/env bash
# Builds dist/Claude-Desktop-Account-Manager-<version>-x86_64.AppImage from a PyInstaller folder build.
# Needs: the project venv with pyinstaller installed, and appimagetool on PATH (or APPIMAGETOOL=/path).
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$root"
name=claude-desktop-account-manager
version="$("$root/.venv/bin/python" -c 'import switcher; print(switcher.__version__)')"
tool="${APPIMAGETOOL:-$(command -v appimagetool || true)}"
[[ -n "$tool" ]] || { echo "appimagetool not found: set APPIMAGETOOL or put it on PATH" >&2; exit 1; }

cd "$root"
"$root/.venv/bin/python" -m PyInstaller --noconfirm --clean packaging/pyinstaller/$name.spec
appdir="$root/build/AppDir"
rm -rf "$appdir"
mkdir -p "$appdir/usr/lib" "$appdir/usr/share/applications" "$appdir/usr/share/icons/hicolor/scalable/apps"
cp -a "dist/$name" "$appdir/usr/lib/$name"
for lib in libstdc++ libxkbcommon; do
  if compgen -G "$appdir/usr/lib/$name/_internal/$lib*.so*" > /dev/null; then
    echo "$lib must not be bundled (see the PyInstaller spec)" >&2; exit 1
  fi
done
install -m 755 packaging/appimage/AppRun "$appdir/AppRun"
install -m 644 packaging/linux/$name.desktop "$appdir/$name.desktop"
install -m 644 packaging/linux/$name.desktop "$appdir/usr/share/applications/$name.desktop"
install -m 644 assets/$name.svg "$appdir/$name.svg"
install -m 644 assets/$name.svg "$appdir/usr/share/icons/hicolor/scalable/apps/$name.svg"
for s in 16 24 32 48 64 128 256 512; do
    f="assets/icons/$name-$s.png"
    [[ -f "$f" ]] && install -Dm 644 "$f" "$appdir/usr/share/icons/hicolor/${s}x${s}/apps/$name.png"
done
cp "assets/icons/$name-256.png" "$appdir/.DirIcon"
doc="$appdir/usr/share/doc/claude-desktop-account-manager"
mkdir -p "$doc"
install -m 644 LICENSE THIRD_PARTY_NOTICES.md packaging/licenses/*.txt switcher/ui/fonts/*-OFL.txt "$doc/"
ARCH=x86_64 "$tool" "$appdir" "dist/Claude-Desktop-Account-Manager-$version-x86_64.AppImage"
echo "built dist/Claude-Desktop-Account-Manager-$version-x86_64.AppImage"
