"""python test_app.py"""
import subprocess
import tempfile
from pathlib import Path

import pillow_heif
from PIL import Image, ImageChops, ImageOps

import app


def frames_hash(path, pix_fmt="rgb24"):
    return subprocess.check_output([app.FFMPEG, "-v", "error", "-i", path, "-map", "0:v", "-pix_fmt", pix_fmt,
                                    "-fps_mode", "passthrough", "-f", "md5", "-"])


with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    im = Image.effect_noise((301, 201), 90).convert("RGB")
    for fmt in app.IMAGE:
        with Image.open(app.save_image(im, d, fmt)) as out:
            same = ImageChops.difference(im, out.convert("RGB")).getbbox() is None
            assert out.size == im.size and (same or "bez strat" not in fmt), fmt
    assert app.save_image(Image.new("RGB", (16384, 2)), d, next(iter(app.IMAGE))).suffix == ".png"

    for fmt in app.VIDEO:
        raw = d / "x.raw.mkv"
        subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=321x241:d=0.5",
                        "-c:v", "libx264rgb", "-qp", "0", raw], check=True)
        before = frames_hash(raw)
        out = app.convert_video(raw, fmt)
        assert not raw.exists() and out.stat().st_size
        assert frames_hash(out) == before or "bez strat" not in fmt, fmt

    raw.write_bytes(b"uszkodzone")
    try:
        app.convert_video(raw, fmt)
    except RuntimeError:
        assert raw.exists(), "nieudana konwersja nie może skasować nagrania"
    else:
        raise AssertionError("brak błędu")
    app.CONFIG = d / "cfg.json"
    app.CONFIG.write_text('{"image": "nieznany", "folder": "/moje"}', "utf-8")
    assert app.load_config() == {"image": next(iter(app.IMAGE)), "video": next(iter(app.VIDEO)), "folder": "/moje",
                                 "hotkeys": app.system.DEFAULT_HOTKEYS}
    # nowe akcje przy starych ustawieniach: skróty użytkownika zostają, nic się nie powtarza
    old = {"full": "Ctrl+Shift+6", "region": "Ctrl+Shift+4", "record": "Ctrl+Shift+5"}
    app.CONFIG.write_text(app.json.dumps({"hotkeys": old}), "utf-8")
    merged = app.load_config()["hotkeys"]
    assert merged | old == merged and len(set(merged.values())) == 6, merged
    assert app.lossless(app.IMAGE, list(app.IMAGE)[1]) == list(app.IMAGE)[0]
    assert app.lossless(app.VIDEO, list(app.VIDEO)[2]) == list(app.VIDEO)[2]
    for saved, expected in (("Alt+Ctrl+Q" if not app.MAC else "Cmd+Ctrl+Q", None), ("Shift+Q", "Ctrl+Shift+3"),
                            ("Ctrl+?", "Ctrl+Shift+3"), (7, "Ctrl+Shift+3")):
        app.CONFIG.write_text(app.json.dumps({"hotkeys": {"full": saved, "obcy": "Ctrl+A"}}), "utf-8")
        assert app.load_config()["hotkeys"] == app.system.DEFAULT_HOTKEYS | {"full": expected or saved}, saved
    app.CONFIG.write_text("[]", "utf-8")
    assert app.load_config()["video"] in app.VIDEO
    # pliki upuszczone w rogu
    out = d / "out"
    webp, avif = list(app.IMAGE)[:2]
    h264, vp9 = list(app.VIDEO)[0], list(app.VIDEO)[3]
    im.save(d / "a.png", compress_level=0)
    im.save(d / "a.bmp")
    im.save(d / "a.jpg", quality=50)
    assert app.compress_file(d / "a.png", out, webp, h264).startswith("a.webp: ")
    assert app.compress_file(d / "a.bmp", out, webp, h264).startswith("a (2).webp: ")
    with Image.open(out / "a.webp") as w:
        assert ImageChops.difference(im, w.convert("RGB")).getbbox() is None
    assert "zostaje oryginał" in app.compress_file(d / "a.jpg", out, webp, h264)

    exif = Image.Exif()
    exif[0x0112] = 6  # zdjęcie pionowe: obrót ma być zastosowany dokładnie raz
    pillow_heif.from_pillow(im).save(d / "iphone.HEIC", exif=exif.tobytes())
    pillow_heif.from_pillow(im).save(d / "bez_exif.heic")
    pillow_heif.options.SAVE_HDR_TO_12_BIT = False
    pillow_heif.from_bytes("RGB;16", (64, 64), bytes(64 * 64 * 6)).save(d / "hdr.heic")
    for fmt in (webp, avif):
        result = app.compress_file(d / "iphone.HEIC", out, fmt, h264)
        assert "→" in result, result
        with Image.open(d / "iphone.HEIC") as a, Image.open(out / ("iphone" + app.IMAGE[fmt][0])) as b:
            assert ImageOps.exif_transpose(b).size == a.size
            assert fmt == avif or ImageChops.difference(a, b.convert("RGB")).getbbox() is None
        assert "→" in app.compress_file(d / "bez_exif.heic", out, fmt, h264)
    assert "(+" in app.compress_file(d / "iphone.HEIC", out, webp, h264)
    assert "10→8 bitów" in app.compress_file(d / "hdr.heic", out, webp, h264)

    gif = [Image.effect_noise((200, 200), 50 + i) for i in range(3)]
    gif[0].save(d / "g.gif", save_all=True, append_images=gif[1:], duration=100)
    app.compress_file(d / "g.gif", out, avif, h264)
    with Image.open(out / "g.avif") as g:
        assert g.n_frames == 3

    for pix_fmt in ("yuv420p", "yuv420p10le", "gbrp"):
        src = d / f"{pix_fmt}.mkv"
        subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=1",
                        "-f", "lavfi", "-i", "sine=d=1", "-pix_fmt", pix_fmt, "-c:v",
                        "libx264rgb" if pix_fmt == "gbrp" else "libx264", "-preset", "ultrafast", "-qp", "0", "-g", "1", src], check=True)
        for fmt, ext in ((h264, ".mkv"), (vp9, ".webm")):
            assert "→" in app.compress_file(src, out, webp, fmt), (pix_fmt, fmt)
            dst = out / (pix_fmt + ext)
            assert frames_hash(dst, pix_fmt) == frames_hash(src, pix_fmt), (pix_fmt, fmt)
            assert b"Audio" in subprocess.run([app.FFMPEG, "-i", dst], capture_output=True).stderr

    for ext in (".mp4", ".mov"):  # już skompresowany stratnie: bezstratny wynik byłby większy
        src = d / ("film" + ext)
        subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x480:d=4",
                        "-vf", "noise=alls=20:allf=t", "-c:v", "libx264", "-crf", "35", "-pix_fmt", "yuv420p", src],
                       check=True)
        for fmt in (h264, vp9):
            assert "zostaje oryginał" in app.compress_file(src, out, webp, fmt)
        assert src.exists()
    assert "→" in app.compress_file(d / "yuv420p.mkv", out, webp, list(app.VIDEO)[4])

    if app.MAC:
        app.system.AGENT = d / "agents" / "x.plist"
        for on in (True, False, False):
            app.system.set_autostart(on)
            assert app.system.autostart_enabled() == on

    before = sorted(out.iterdir())
    (d / "x.pdf").write_bytes(b"%PDF")
    Image.new("I;16", (9, 9)).save(d / "16.png")
    for bad in ("x.pdf", "16.png", "brak.png"):
        try:
            app.compress_file(d / bad, out, webp, h264)
        except Exception:
            pass
        else:
            raise AssertionError(bad)
    assert sorted(out.iterdir()) == before, "po błędzie nie zostają śmieci"
print("OK")
