#!/bin/sh
# Buduje dist/Dumpy.app; "release" daje wersję do udostępniania (wymaga: .venv/bin/python -m pip install -r requirements.txt pyinstaller)
set -e
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
.venv/bin/pyinstaller --noconfirm --log-level WARN --windowed --name Dumpy --icon "$PWD/logo/dumpy.png" \
    --osx-bundle-identifier local.dumpy --collect-all imageio_ffmpeg --collect-all pillow_heif \
    --specpath "$work" --workpath "$work" --distpath dist app.py
rm -rf dist/Dumpy
# LSUIElement: aplikacja żyje w górnym pasku, bez ikony w Docku; zmiana pliku wymaga ponownego podpisu
plutil -replace LSUIElement -bool true dist/Dumpy.app/Contents/Info.plist
plutil -replace CFBundleShortVersionString -string 1.0 dist/Dumpy.app/Contents/Info.plist
codesign --force --deep --sign - dist/Dumpy.app
if [ "$1" != release ]; then
    # Stała tożsamość: bez niej każda przebudowa traci zgodę na nagrywanie ekranu. Tylko na własny użytek,
    # bo inna aplikacja podająca się za local.dumpy też dostałaby tę zgodę.
    codesign --force --sign - -r='designated => identifier "local.dumpy"' dist/Dumpy.app
fi
