"""Sprawdzanie i instalowanie nowych wydań z GitHuba (Windows, macOS)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

VERSION = "1.1"
MAC = sys.platform == "darwin"
LATEST = "https://api.github.com/repos/Metylomorfina/dumpy/releases/latest"
ASSET = "Dumpy-macOS-Intel.zip" if MAC else "Dumpy-Windows.zip"
NO_WINDOW = 0 if MAC else subprocess.CREATE_NO_WINDOW

# Podmiana czeka, aż Dumpy się zamknie (dokończy też zapisy). Nieudana przywraca starą wersję.
# $1 pid, $2 folder roboczy, $3 aplikacja
MAC_SWAP = '''
while kill -0 "$1" 2>/dev/null; do sleep 0.3; done
mv "$3" "$2/old.app" && { mv "$2/new/Dumpy.app" "$3" || mv "$2/old.app" "$3"; }
open "$3"
[ -d "$3" ] && rm -rf "$2"
'''
# Tylko własne pliki Dumpy: w tym samym folderze użytkownik może trzymać coś jeszcze.
WINDOWS_SWAP = r'''
param($id, $work, $app)
Wait-Process -Id $id -ErrorAction SilentlyContinue
$old = Join-Path $work 'old'; $new = Join-Path $work 'new\Dumpy'
New-Item $old -ItemType Directory | Out-Null
function Move-Retry($from, $to) {
    for ($i = 0; ; $i++) {
        try { Move-Item -LiteralPath $from $to -ErrorAction Stop; return }
        catch { if ($i -ge 40) { throw }; Start-Sleep -Milliseconds 500 }
    }
}
$names = 'Dumpy.exe', '_internal'
try {
    foreach ($n in $names) { Move-Retry (Join-Path $app $n) (Join-Path $old $n) }
    foreach ($n in $names) { Move-Retry (Join-Path $new $n) (Join-Path $app $n) }
} catch {
    foreach ($n in $names) {
        $saved = Join-Path $old $n; $place = Join-Path $app $n
        if (Test-Path -LiteralPath $saved) {
            if (Test-Path -LiteralPath $place) { Remove-Item -LiteralPath $place -Recurse -Force }
            Move-Item -LiteralPath $saved $place
        }
    }
}
Start-Process (Join-Path $app 'Dumpy.exe') -WorkingDirectory $app
if (-not (Get-ChildItem -LiteralPath $old)) { Remove-Item -LiteralPath $work -Recurse -Force }
elseif ((Test-Path -LiteralPath (Join-Path $app 'Dumpy.exe')) -and (Test-Path -LiteralPath (Join-Path $app '_internal'))) {
    Remove-Item -LiteralPath $work -Recurse -Force
}
'''


def curl(*args):
    # curl jest w obu systemach i używa ich certyfikatów; Python w paczce na macOS nie ma własnych
    r = subprocess.run(["curl", "-fsSL", "--proto", "=https", "--connect-timeout", "15", "--speed-time", "60",
                        "--speed-limit", "1000", *args], stdin=subprocess.DEVNULL, capture_output=True,
                       creationflags=NO_WINDOW)
    if r.returncode:
        raise RuntimeError(f"Brak połączenia z GitHubem: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def number(version):
    return tuple(int(part) for part in version.split("."))


def available():
    """Nowsze wydanie {"version", "url", "sha256"} albo None."""
    release = json.loads(curl(LATEST))
    version = release["tag_name"].removeprefix("v")
    if number(version) <= number(VERSION):
        return None
    for asset in release["assets"]:
        if asset["name"] == ASSET and re.fullmatch("sha256:[0-9a-f]{64}", asset.get("digest") or ""):
            return {"version": version, "url": asset["browser_download_url"], "sha256": asset["digest"][7:]}
    return None  # wydanie bez paczki na ten system


def target():
    """Pakiet .app albo folder z Dumpy.exe."""
    return Path(sys.executable).parents[2] if MAC else Path(sys.executable).parent


def check_signature(new, current):
    """Nową wersję musiał podpisać ten sam klucz co działającą."""
    shown = subprocess.run(["codesign", "-d", "-r-", current], capture_output=True, text=True).stdout
    requirement = re.search("^(?:# )?designated => (.+)$", shown, re.MULTILINE)
    if not requirement or subprocess.run(
            ["codesign", "--verify", "--deep", "--strict", f"-R={requirement[1]}", new], capture_output=True).returncode:
        raise RuntimeError("Aktualizacja ma inny podpis niż ta wersja Dumpy, więc jej nie instaluję.")


def download(release, app):
    """Pobiera i sprawdza wydanie. Zwraca folder roboczy na tym samym dysku co aplikacja."""
    try:
        work = Path(tempfile.mkdtemp(prefix=".dumpy-update-", dir=app.parent if MAC else app))
    except OSError as e:
        raise RuntimeError(f"Dumpy nie może zapisywać w swoim folderze, przenieś je w inne miejsce: {e}")
    try:
        archive = work / ASSET
        curl("-o", archive, release["url"])
        with archive.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != release["sha256"]:
                raise RuntimeError("Pobrana aktualizacja jest uszkodzona, spróbuj ponownie.")
        if MAC:  # ditto zachowuje dowiązania i prawa plików, zipfile nie
            subprocess.run(["ditto", "-xk", archive, work / "new"], check=True, capture_output=True)
            check_signature(work / "new" / "Dumpy.app", app)
        else:
            with zipfile.ZipFile(archive) as z:
                z.extractall(work / "new")
            for name in ("Dumpy.exe", "_internal"):
                if not (work / "new" / "Dumpy" / name).exists():
                    raise RuntimeError("Paczka z aktualizacją jest niepełna.")
        archive.unlink()
        return work
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def install(work, app):
    """Uruchamia podmianę, która rusza po zamknięciu tego procesu."""
    if MAC:
        command = ["/bin/sh", "-c", MAC_SWAP, "dumpy-update"]
    else:
        script = work / "update.ps1"
        script.write_text(WINDOWS_SWAP, "ascii")
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script]
    subprocess.Popen([*command, str(os.getpid()), work, app], cwd=tempfile.gettempdir(), start_new_session=MAC,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=NO_WINDOW,
                     # bez tego nowa kopia wzięłaby się za proces potomny starej
                     env=os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"})
