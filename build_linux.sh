#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PY=".venv/bin/python"
PIP=".venv/bin/pip"
PYINSTALLER=".venv/bin/pyinstaller"
APPDIR="build/Dumpy.AppDir"
OUT="dist/Dumpy-x86_64.AppImage"
TOOL="build/appimagetool-x86_64.AppImage"

if [ ! -x "$PYINSTALLER" ]; then
    echo "Installing PyInstaller into .venv..."
    "$PIP" install pyinstaller
fi

mkdir -p build dist
if [ ! -x "$TOOL" ]; then
    echo "Downloading appimagetool..."
    curl -fsSL -o "$TOOL" "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
    chmod +x "$TOOL"
fi

echo "Building Dumpy binary with PyInstaller..."
rm -rf build/pyi dist/Dumpy "$APPDIR" "$OUT"
"$PYINSTALLER" \
    --noconfirm \
    --clean \
    --windowed \
    --name Dumpy \
    --workpath build/pyi \
    --distpath dist \
    --icon logo/dumpy.png \
    --collect-all pillow_heif \
    --hidden-import=PIL._tkinter_finder \
    --hidden-import=PIL.ImageTk \
    --hidden-import=dbus \
    --hidden-import=dbus.mainloop.glib \
    --hidden-import=dbus.service \
    --hidden-import=gi \
    --hidden-import=gi.repository.GLib \
    --hidden-import=gi.repository.Gdk \
    --hidden-import=gi.repository.Gtk \
    --hidden-import=gi.repository.GtkLayerShell \
    --hidden-import=corner_linux \
    --hidden-import=tray_linux \
    --hidden-import=hotkeys_linux \
    --hidden-import=screencast_linux \
    --hidden-import=dbus_linux \
    --exclude-module=imageio_ffmpeg.binaries \
    app.py

echo "Assembling AppDir..."
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a dist/Dumpy/. "$APPDIR/usr/bin/"
cp logo/dumpy.png "$APPDIR/dumpy.png"
cp logo/dumpy.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/local.dumpy.png"

cat > "$APPDIR/local.dumpy.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Dumpy
Comment=Screenshots, screen recordings, and batch media compression
Exec=Dumpy
Icon=dumpy
Categories=Utility;AudioVideo;
Terminal=false
EOF
cp "$APPDIR/local.dumpy.desktop" "$APPDIR/usr/share/applications/local.dumpy.desktop"

cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/Dumpy" "$@"
EOF
chmod +x "$APPDIR/AppRun"

echo "Packing AppImage..."
ARCH=x86_64 "$TOOL" --appimage-extract-and-run "$APPDIR" "$OUT"
chmod +x "$OUT"
ls -lh "$OUT"
echo "Done: $OUT"
