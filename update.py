"""Checks for and installs new releases from GitHub (Windows, macOS)."""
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

from lang import tr

VERSION = "1.15.1"
MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
LATEST = "https://api.github.com/repos/Metylomorfina/dumpy/releases/latest"
ASSET = ("Dumpy-macOS-Intel.zip" if MAC
         else "Dumpy-x86_64.AppImage" if LINUX
         else "Dumpy-Windows.zip")
NO_WINDOW = 0 if (MAC or LINUX) else subprocess.CREATE_NO_WINDOW

# The swap waits until Dumpy closes (and finishes saving). A failed one restores the old version.
# $1 pid, $2 working folder, $3 application
MAC_SWAP = '''
while kill -0 "$1" 2>/dev/null; do sleep 0.3; done
mv "$3" "$2/old.app" && { mv "$2/new/Dumpy.app" "$3" || mv "$2/old.app" "$3"; }
open "$3"
[ -d "$3" ] && rm -rf "$2"
'''
# $1 pid, $2 working folder, $3 AppImage file
LINUX_SWAP = '''
while kill -0 "$1" 2>/dev/null; do sleep 0.3; done
mv "$3" "$2/old.AppImage" && { mv "$2/new/Dumpy-x86_64.AppImage" "$3" && chmod +x "$3" || mv "$2/old.AppImage" "$3"; }
[ -x "$3" ] && "$3" >/dev/null 2>&1 &
[ -f "$3" ] && rm -rf "$2"
'''
# Only Dumpy's own files: the user may keep other things in the same folder.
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
    # curl is present on both systems and uses their certificates; Python bundled on macOS has none of its own
    r = subprocess.run(["curl", "-fsSL", "--proto", "=https", "--connect-timeout", "15", "--speed-time", "60",
                        "--speed-limit", "1000", *args], stdin=subprocess.DEVNULL, capture_output=True,
                       creationflags=NO_WINDOW)
    if r.returncode:
        raise RuntimeError(tr("Cannot connect to GitHub: {}").format(r.stderr.decode(errors="replace").strip()))
    return r.stdout


def number(version):
    return tuple(int(part) for part in version.split("."))


def available():
    """A newer release {"version", "url", "sha256"} or None."""
    release = json.loads(curl(LATEST))
    version = release["tag_name"].removeprefix("v")
    if number(version) <= number(VERSION):
        return None
    for asset in release["assets"]:
        if asset["name"] == ASSET and re.fullmatch("sha256:[0-9a-f]{64}", asset.get("digest") or ""):
            return {"version": version, "url": asset["browser_download_url"], "sha256": asset["digest"][7:]}
    return None  # a release without a package for this system


def target():
    """The .app bundle, the .AppImage file, or the folder with Dumpy.exe."""
    if MAC:
        return Path(sys.executable).parents[2]
    if LINUX:
        return Path(os.environ["APPIMAGE"]) if os.environ.get("APPIMAGE") else Path(sys.executable)
    return Path(sys.executable).parent


def check_signature(new, current):
    """The new version must be signed with the same key as the running one."""
    shown = subprocess.run(["codesign", "-d", "-r-", current], capture_output=True, text=True).stdout
    requirement = re.search("^(?:# )?designated => (.+)$", shown, re.MULTILINE)
    if not requirement or subprocess.run(
            ["codesign", "--verify", "--deep", "--strict", f"-R={requirement[1]}", new], capture_output=True).returncode:
        raise RuntimeError(tr("The update has a different signature than this version of Dumpy, so it was not installed."))


def download(release, app):
    """Downloads and verifies a release. Returns a working folder on the same disk as the app."""
    try:
        work = Path(tempfile.mkdtemp(prefix=".dumpy-update-", dir=app.parent if (MAC or LINUX) else app))
    except OSError as e:
        raise RuntimeError(
            tr("Dumpy cannot write to its own folder, move it somewhere else: {}").format(e))
    try:
        archive = work / ASSET
        curl("-o", archive, release["url"])
        with archive.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != release["sha256"]:
                raise RuntimeError(tr("The downloaded update is damaged, try again."))
        if MAC:  # ditto keeps links and file permissions, zipfile does not
            subprocess.run(["ditto", "-xk", archive, work / "new"], check=True, capture_output=True)
            check_signature(work / "new" / "Dumpy.app", app)
            archive.unlink()
        elif LINUX:
            with archive.open("rb") as f:
                if f.read(4) != b"\x7fELF":
                    raise RuntimeError(tr("The downloaded update is damaged, try again."))
            archive.chmod(0o755)
            new_dir = work / "new"
            new_dir.mkdir(exist_ok=True)
            archive.rename(new_dir / ASSET)
        else:
            with zipfile.ZipFile(archive) as z:
                z.extractall(work / "new")
            for name in ("Dumpy.exe", "_internal"):
                if not (work / "new" / "Dumpy" / name).exists():
                    raise RuntimeError(tr("The update package is incomplete."))
            archive.unlink()
        return work
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def install(work, app):
    """Starts the swap, which begins once this process has exited."""
    if MAC:
        command = ["/bin/sh", "-c", MAC_SWAP, "dumpy-update"]
    elif LINUX:
        command = ["/bin/sh", "-c", LINUX_SWAP, "dumpy-update"]
    else:
        script = work / "update.ps1"
        script.write_text(WINDOWS_SWAP, "ascii")
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script]
    subprocess.Popen([*command, str(os.getpid()), work, app], cwd=tempfile.gettempdir(),
                     start_new_session=MAC or LINUX,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=NO_WINDOW,
                     # otherwise the new copy would take itself for a child process of the old one
                     env=os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"})
