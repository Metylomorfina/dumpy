#!/bin/bash
# Buduje dist/Dumpy.app i dist/Dumpy-macOS-Intel.zip (wymaga: .venv/bin/python -m pip install -r requirements.txt pyinstaller)
set -e
cd "$(dirname "$0")"
work=$(mktemp -d)
keychains=()
while IFS= read -r line; do keychains+=("$line"); done < <(security list-keychains -d user | sed -E 's/^ *"(.*)"$/\1/')
trap 'security list-keychains -d user -s "${keychains[@]}"; rm -rf "$work"' EXIT

# Własny klucz podpisu. Dzięki niemu zgoda na nagrywanie ekranu zostaje po aktualizacji, a Dumpy przyjmuje
# tylko aktualizacje podpisane tym samym kluczem. Zgubienie folderu oznacza, że stare wersje odrzucą nowe.
keys=~/.dumpy-signing
if [ ! -f "$keys/key.p12" ]; then
    mkdir -p "$keys" && chmod 700 "$keys"
    printf '[req]\ndistinguished_name=dn\nx509_extensions=v\nprompt=no\n[dn]\nCN=Dumpy\n[v]\nbasicConstraints=critical,CA:false\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=critical,codeSigning\n' > "$work/cert.cnf"
    /usr/bin/openssl req -x509 -newkey rsa:2048 -nodes -days 7300 -config "$work/cert.cnf" \
        -keyout "$work/key.pem" -out "$work/cert.pem" 2>/dev/null
    /usr/bin/openssl pkcs12 -export -inkey "$work/key.pem" -in "$work/cert.pem" -out "$keys/key.p12" -passout pass:dumpy
fi
identity=$(/usr/bin/openssl pkcs12 -in "$keys/key.p12" -passin pass:dumpy -nokeys 2>/dev/null |
    /usr/bin/openssl x509 -noout -fingerprint -sha1 | cut -d= -f2 | tr -d :)
security create-keychain -p dumpy "$work/sign.keychain-db"
security unlock-keychain -p dumpy "$work/sign.keychain-db"
security import "$keys/key.p12" -k "$work/sign.keychain-db" -P dumpy -T /usr/bin/codesign >/dev/null
security set-key-partition-list -S apple-tool:,apple: -s -k dumpy "$work/sign.keychain-db" >/dev/null

.venv/bin/pyinstaller --noconfirm --log-level WARN --windowed --name Dumpy --icon "$PWD/logo/dumpy.png" \
    --osx-bundle-identifier local.dumpy --collect-all imageio_ffmpeg --collect-all pillow_heif \
    --specpath "$work" --workpath "$work" --distpath dist app.py
rm -rf dist/Dumpy
# LSUIElement: aplikacja żyje w górnym pasku, bez ikony w Docku; zmiana pliku wymaga ponownego podpisu
plutil -replace LSUIElement -bool true dist/Dumpy.app/Contents/Info.plist
plutil -replace CFBundleShortVersionString -string "$(.venv/bin/python -c 'import update; print(update.VERSION)')" \
    dist/Dumpy.app/Contents/Info.plist
security list-keychains -d user -s "${keychains[@]}" "$work/sign.keychain-db"  # codesign szuka klucza tylko na liście
codesign --force --deep --keychain "$work/sign.keychain-db" --sign "$identity" dist/Dumpy.app
codesign --verify --deep --strict dist/Dumpy.app
ditto -ck --keepParent dist/Dumpy.app dist/Dumpy-macOS-Intel.zip
