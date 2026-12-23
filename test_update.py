"""python test_update.py"""
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import update

real_curl = update.curl
digest = "sha256:" + "a" * 64


def release(tag, name=update.ASSET, digest=digest):
    data = {"tag_name": tag, "assets": [{"name": name, "digest": digest, "browser_download_url": "https://x/y.zip"}]}
    update.curl = lambda *a: json.dumps(data).encode()
    return update.available()


update.VERSION = "1.9"
assert release("v1.10") == {"version": "1.10", "url": "https://x/y.zip", "sha256": "a" * 64}
assert release("v2.0")["version"] == "2.0"
for tag in ("v1.9", "v1.8.5", "v0.10"):
    assert release(tag) is None, tag
assert release("v2.0", name="Dumpy-Linux.zip") is None
assert release("v2.0", digest=None) is None, "without a checksum there is nothing to verify"
try:
    real_curl("http://example.com")  # https only
except RuntimeError:
    pass
else:
    raise AssertionError("http")

with tempfile.TemporaryDirectory() as d:
    home = Path(d) / "my folder ż"
    app = home / "Dumpy.app" if update.MAC else home
    for root, version in ((app, "old"), (Path(d) / "Dumpy", "new")):
        (root / "_internal").mkdir(parents=True)
        (root / "Dumpy.exe").write_text(version)
        (root / "_internal" / "lib").write_text(version)
    (home / "mine.txt").write_text("user data")
    packed = Path(d) / "p.zip"
    prefix = "Dumpy.app" if update.MAC else "Dumpy"
    with zipfile.ZipFile(packed, "w") as z:
        for f in (Path(d) / "Dumpy").rglob("*"):
            z.write(f, Path(prefix) / f.relative_to(Path(d) / "Dumpy"))
    update.curl = lambda flag, path, url: Path(path).write_bytes(packed.read_bytes())
    before = sorted(home.iterdir())
    good = {"url": "", "sha256": hashlib.sha256(packed.read_bytes()).hexdigest()}
    bad = [good | {"sha256": "0" * 64}] + ([good] if update.MAC else [])  # on macOS also no signature
    for r in bad:
        try:
            update.download(r, app)
        except RuntimeError:
            assert sorted(home.iterdir()) == before, "no leftovers after a rejection"
        else:
            raise AssertionError(r)

    update.check_signature = lambda new, current: None
    if update.LINUX:
        app_img = home / "Dumpy-x86_64.AppImage"
        app_img.write_bytes(b"\x7fELF-old")
        app_img.chmod(0o755)
        new_img = home / "new.AppImage"
        new_img.write_bytes(b"\x7fELF-new")
        rel_linux = {"version": "2.0", "url": new_img.as_uri(),
                     "sha256": hashlib.sha256(new_img.read_bytes()).hexdigest()}
        import shutil
        old_curl = update.curl
        update.curl = lambda *args: shutil.copy(new_img, args[1])
        try:
            work_l = update.download(rel_linux, app_img)
        finally:
            update.curl = old_curl
        update.LINUX_SWAP = update.LINUX_SWAP.replace('[ -x "$3" ] && "$3" >/dev/null 2>&1 &', "")
        subprocess.run([sys.executable, "-c",
                        f"import update, time; from pathlib import Path\n"
                        f"update.LINUX_SWAP = {update.LINUX_SWAP!r}\n"
                        f"update.install(Path({str(work_l)!r}), Path({str(app_img)!r})); time.sleep(0.5)\n"
                        f"assert Path({str(app_img)!r}).read_bytes() == b'\\x7fELF-old'"], check=True)
        for _ in range(50):
            if not work_l.exists():
                break
            time.sleep(0.1)
        assert not work_l.exists()
        assert app_img.read_bytes() == b"\x7fELF-new"
        assert (home / "mine.txt").read_text() == "user data"
        print("OK")
        raise SystemExit(0)
    update.MAC_SWAP = update.MAC_SWAP.replace('open "$3"', "")
    update.WINDOWS_SWAP = "\n".join(
        line for line in update.WINDOWS_SWAP.splitlines() if not line.startswith("Start-Process"))
    work = update.download(good, app)
    # the swap has to wait for the process that ordered it to end
    subprocess.run([sys.executable, "-c", f"import update, time; from pathlib import Path\n"
                    f"update.MAC_SWAP = {update.MAC_SWAP!r}; update.WINDOWS_SWAP = {update.WINDOWS_SWAP!r}\n"
                    f"update.install(Path({str(work)!r}), Path({str(app)!r})); time.sleep(2)\n"
                    f"assert Path({str(app / 'Dumpy.exe')!r}).read_text() == 'old'"], check=True)
    for _ in range(100):
        if not work.exists():
            break
        time.sleep(.2)
    assert sorted(home.iterdir()) == before, sorted(home.iterdir())
    assert (app / "Dumpy.exe").read_text() == (app / "_internal" / "lib").read_text() == "new"
    assert (home / "mine.txt").read_text() == "user data"
print("OK")
