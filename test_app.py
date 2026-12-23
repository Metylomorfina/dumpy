"""python test_app.py"""
import subprocess
import tempfile
from pathlib import Path

import pillow_heif
from PIL import Image, ImageChops, ImageCms, ImageOps
from PIL.PngImagePlugin import PngInfo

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
            assert out.size == im.size and (same or "lossless" not in fmt), fmt
    assert app.save_image(Image.new("RGB", (16384, 2)), d, next(iter(app.IMAGE))).suffix == ".png"

    for fmt in app.VIDEO:
        raw = d / "x.raw.mkv"
        subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=321x241:d=0.5",
                        "-c:v", "libx264rgb", "-qp", "0", raw], check=True)
        before = frames_hash(raw)
        out = app.convert_video(raw, fmt)
        assert not raw.exists() and out.stat().st_size
        assert frames_hash(out) == before or "lossless" not in fmt, fmt

    for fmt in app.VIDEO:  # a tiny recorded area
        subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=33x17:d=0.5",
                        "-c:v", "libx264rgb", "-qp", "0", raw], check=True)
        assert app.convert_video(raw, fmt).stat().st_size, fmt

    raw.write_bytes(b"damaged")
    try:
        app.convert_video(raw, fmt)
    except RuntimeError:
        assert raw.exists(), "a failed conversion must not delete the recording"
    else:
        raise AssertionError("no error")
    app.CONFIG = d / "cfg.json"
    app.CONFIG.write_text('{"image": "unknown", "folder": "/mine"}', "utf-8")
    assert app.load_config() == {"image": next(iter(app.IMAGE)), "video": next(iter(app.VIDEO)), "folder": "/mine",
                                 "hotkeys": app.system.DEFAULT_HOTKEYS, "system_audio": app.audio.SYSTEM_AUDIO,
                                 "microphone": False, "language": app.lang.system_language(), "monitor": "",
                                 "custom_presets": {}}
    app.CONFIG.write_text('{"monitor": "Monitor 2"}', "utf-8")
    assert app.load_config()["monitor"] == "Monitor 2"
    app.CONFIG.write_text('{"microphone": true, "system_audio": 1, "language": "xx"}', "utf-8")
    loaded = app.load_config()
    # format names saved by version 1.1
    for key, options, names in (
            ("image", app.IMAGE, ("WebP: ok. −45 do −65%, bez strat", "AVIF 95: ok. −80 do −90%, strata niewidoczna",
                                  "AVIF 80: ok. −90 do −99%, strata mała")),
            ("video", app.VIDEO, ("H.264 szybki (MKV): ok. −75%, bez strat, czas 1–2×",
                                  "H.264 mocny (MKV): ok. −80 do −85%, bez strat, czas 2–4×",
                                  "H.264 maks. (MKV): ok. −90%, bez strat, czas 4–7×",
                                  "VP9 (WebM): ok. −60%, bez strat, czas 1–2×",
                                  "AV1 (MP4): ok. −98%, strata mała, czas 6–9×"))):
        assert [app.english_option(name) for name in names] == list(options)[:len(names)]
        app.CONFIG.write_text(app.json.dumps({key: names[-1]}), "utf-8")
        assert app.load_config()[key] == list(options)[len(names) - 1]
    assert loaded["microphone"] is True and loaded["system_audio"] == app.audio.SYSTEM_AUDIO
    assert loaded["language"] in app.lang.LANGUAGES
    # new actions with old settings: the user's shortcuts stay and nothing repeats
    old = {"full": "Ctrl+Shift+6", "region": "Ctrl+Shift+4", "record": "Ctrl+Shift+5",
           "full_lossless": "Ctrl+Shift+3"}  # removed in 1.10
    app.CONFIG.write_text(app.json.dumps({"hotkeys": old}), "utf-8")
    merged = app.load_config()["hotkeys"]
    del old["full_lossless"]
    assert merged | old == merged and len(set(merged.values())) == len(merged) == 5, merged
    alt = app.system.ALT
    combos = {"full": "Ctrl+Shift+3", "region": "Ctrl+Shift+E", "record": f"Ctrl+{alt}+F5", "record_region": "Shift+F6",
              "record_sound": "Ctrl+Shift+9"}
    more = {k: set(c.split("+")) for k, c in app.system.with_lossless(combos).items() if k not in combos}
    assert more == {"full_lossless": {"Ctrl", "Shift", alt, "3"}, "record_region_lossless": {"Shift", alt, "F6"}}, more
    taken = combos | {"region": app.system.with_lossless(combos)["full_lossless"]}  # the user's own shortcut wins
    assert "full_lossless" not in app.system.with_lossless(taken)
    assert app.lossless(app.IMAGE, list(app.IMAGE)[1]) == list(app.IMAGE)[0]
    assert app.lossless(app.VIDEO, list(app.VIDEO)[2]) == list(app.VIDEO)[2]
    for saved, expected in (("Alt+Ctrl+Q" if not app.MAC else "Cmd+Ctrl+Q", None), ("Shift+Q", "Ctrl+Shift+3"),
                            ("Ctrl+?", "Ctrl+Shift+3"), (7, "Ctrl+Shift+3")):
        app.CONFIG.write_text(app.json.dumps({"hotkeys": {"full": saved, "other": "Ctrl+A"}}), "utf-8")
        assert app.load_config()["hotkeys"] == app.system.DEFAULT_HOTKEYS | {"full": expected or saved}, saved
    app.CONFIG.write_text("[]", "utf-8")
    assert app.load_config()["video"] in app.VIDEO
    # files dropped in the corner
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
    assert "keeping the original" in app.compress_file(d / "a.jpg", out, webp, h264)

    exif = Image.Exif()
    exif[0x0112] = 6  # portrait photo: rotation must be applied exactly once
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
    assert "10→8 bits" in app.compress_file(d / "hdr.heic", out, webp, h264)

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

    # sound from a video: the same samples, without encoding again
    for codec, ext, options in (("aac", ".m4a", []), ("libmp3lame", ".mp3", []), ("libopus", ".opus", []),
                                ("flac", ".flac", []), ("pcm_s16le", ".flac", []), ("ac3", ".mka", [])):
        src = d / f"sound {codec}.mkv"
        subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=64x64:d=2", "-f", "lavfi",
                        "-i", "sine=d=2:r=48000", "-c:v", "libx264", "-c:a", codec, src], check=True)
        assert app.extract_sound(src, out).startswith(f"sound {codec}{ext}: ")
        dst = out / f"sound {codec}{ext}"
        info = app.file_info(dst)
        assert "Audio: " in info and "Video: " not in info, info
        if codec != "pcm_s16le":
            packets = [[line for line in subprocess.check_output(
                [app.FFMPEG, "-v", "error", "-i", f, "-map", "0:a", "-c", "copy", "-f", "streamhash", "-"]
            ).splitlines() if not line.startswith(b"#tb ")] for f in (src, dst)]
            assert packets[0] == packets[1], codec
        else:
            samples = [subprocess.check_output([app.FFMPEG, "-v", "error", "-i", f, "-map", "0:a", "-f", "s16le", "-"])
                       for f in (src, dst)]
            assert samples[0] == samples[1]
    before = sorted(out.iterdir())
    subprocess.run([app.FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x64:d=1", d / "silent.mp4"], check=True)
    for bad in ("silent.mp4", "a.png", "missing.mp4"):
        try:
            app.extract_sound(d / bad, out)
        except RuntimeError:
            assert sorted(out.iterdir()) == before
        else:
            raise AssertionError(bad)

    app.SAVING.add("sound aac.")  # a recording that is still being saved
    for drop in (lambda: app.extract_sound(d / "sound aac.mp4", out),
                 lambda: app.compress_file(d / "sound aac.mp4", out, next(iter(app.IMAGE)), next(iter(app.VIDEO)))):
        try:
            drop()
        except RuntimeError as e:
            assert "still being saved" in str(e) and sorted(out.iterdir()) == before
        else:
            raise AssertionError("a file still being written was accepted")
    app.SAVING.clear()

    for ext in (".mp4", ".mov"):  # already compressed with loss: a lossless result would be larger
        src = d / ("film" + ext)
        subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x480:d=4",
                        "-vf", "noise=alls=20:allf=t", "-c:v", "libx264", "-crf", "35", "-pix_fmt", "yuv420p", src],
                       check=True)
        for fmt in (h264, vp9):
            assert "keeping the original" in app.compress_file(src, out, webp, fmt)
        assert src.exists()
    assert "→" in app.compress_file(d / "yuv420p.mkv", out, webp, list(app.VIDEO)[4])

    # removing metadata: the picture stays identical, location and the rest are gone
    exif = Image.Exif()
    exif[0x010F] = "SecretPhone"
    exif[0x0112] = 6
    exif.get_ifd(0x8825)[1] = "N"
    exif.get_ifd(0x8825)[2] = (52.0, 13.0, 47.0)
    xmp = b'<x:xmpmeta xmlns:x="adobe:ns:meta/">SecretPlace</x:xmpmeta>'
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    text = PngInfo()
    text.add_text("Comment", "SecretNote")
    photo = Image.effect_noise((161, 90), 60).convert("RGB")
    private = {".jpg": {"comment": b"SecretNote", "progressive": True, "restart_marker_blocks": 3}, ".png": {"pnginfo": text},
               ".webp": {}, ".avif": {}, ".heic": {}}
    for ext, options in private.items():
        src = d / ("private" + ext)
        if ext == ".heic":
            photo.info = {"icc_profile": icc}
            pillow_heif.from_pillow(photo).save(src, exif=exif.tobytes(), xmp=xmp)
        else:
            photo.save(src, exif=exif, xmp=xmp, icc_profile=icc, **options)
        if ext == ".jpg":  # a second image after the end, like previews added by phones
            src.write_bytes(src.read_bytes() + src.read_bytes())
        assert b"Secret" in src.read_bytes(), ext
        assert app.remove_metadata(src, out) == f"private{ext}: saved without metadata"
        assert b"Secret" not in (out / src.name).read_bytes(), ext
        with Image.open(src) as a, Image.open(out / src.name) as b:
            assert a.info["icc_profile"] == b.info["icc_profile"], ext
            assert not b.getexif().get_ifd(0x8825), ext
            a, b = ImageOps.exif_transpose(a), ImageOps.exif_transpose(b)
            assert a.size == b.size and ImageChops.difference(a, b).getbbox() is None, ext
    src = d / "private.mov"
    subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=64x64:d=1", "-f", "lavfi", "-i",
                    "sine=d=1", "-pix_fmt", "yuv420p", "-movflags", "use_metadata_tags", "-metadata",
                    "com.apple.quicktime.location.ISO6709=SecretPlace", "-metadata", "creation_time=2021-02-03T04:05:06Z",
                    "-metadata:s:v", "handler_name=SecretPhone", src], check=True)
    assert b"SecretPlace" in src.read_bytes() and b"SecretPhone" in src.read_bytes()
    app.remove_metadata(src, out)
    assert b"Secret" not in (out / src.name).read_bytes() and "2021" not in app.file_info(out / src.name)
    hashes = [subprocess.check_output([app.FFMPEG, "-v", "error", "-i", f, "-map", "0", "-c", "copy", "-f", "streamhash", "-"])
              for f in (src, out / src.name)]
    assert hashes[0] == hashes[1]
    before = sorted(out.iterdir())
    (d / "fake.jpg").write_bytes(b"\xff\xd8 not a photo")
    for bad in ("g.gif", "fake.jpg"):
        try:
            app.remove_metadata(d / bad, out)
        except RuntimeError as e:
            assert "cannot remove metadata" in str(e) and sorted(out.iterdir()) == before
        else:
            raise AssertionError(bad)

    # the compatible format: plays everywhere, also from an odd size, and keeps colors
    compatible = list(app.VIDEO)[5]
    raw = d / "odd.raw.mkv"
    subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=0xE04020:s=321x241:d=1:r=30,format=gbrp",
                    "-f", "lavfi", "-i", "sine=d=1:r=48000", "-c:v", "libx264rgb", "-qp", "0", "-c:a", "flac", raw], check=True)
    for fmt in list(app.VIDEO)[4:]:
        copy = d / "copy.raw.mkv"
        copy.write_bytes(raw.read_bytes())
        dst = app.convert_video(copy, fmt)
        pixel = subprocess.check_output([app.FFMPEG, "-v", "error", "-i", dst, "-vf", "format=gbrp,format=rgb24", "-frames:v",
                                         "1", "-f", "rawvideo", "-"])[:3]
        limit = 8 if (app.LINUX and "H.265 GPU" in fmt) else 4
        assert max(abs(a - b) for a, b in zip(pixel, (0xE0, 0x40, 0x20))) <= limit, (fmt, pixel)
        info = app.file_info(dst)
        assert "bt709" in info, fmt
        if "H.264 GPU" in fmt:
            assert "h264 (High)" in info and "yuv420p" in info and "320x240" in info, info
        elif "H.265 GPU" in fmt:
            assert "hevc" in info and "320x240" in info, info
    # cards that do not work: the processor takes over and the message says so
    gpu = list(app.VIDEO)[6]
    if app.MAC:  # every Mac has a hardware encoder, but it rejects very small pictures
        subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:d=1:r=30", "-c:v",
                        "libx264rgb", "-qp", "0", copy], check=True)
        dst = app.convert_video(copy, gpu)
        assert dst not in app.WITHOUT_GPU and "h264 (High)" in app.file_info(dst) and "bt709" in app.file_info(dst)
    cards, app.GPU = app.GPU, ["h264_missing -cq 21", "libx264 -bad_option 1", app.GPU[-1]]
    copy.write_bytes(raw.read_bytes())
    dst = app.convert_video(copy, gpu)
    assert dst in app.WITHOUT_GPU and "h264 (High)" in app.file_info(dst) and not copy.exists()
    assert "without the graphics card" in app.compress_file(d / "gbrp.mkv", out, webp, gpu)
    copy.write_bytes(b"damaged")
    try:
        app.convert_video(copy, gpu)
    except RuntimeError:
        assert copy.exists()
    else:
        raise AssertionError("damaged")
    app.GPU = cards
    dropped = d / "dropped.mp4"  # sound that players cannot open in MP4 becomes AAC
    app.compress_video(d / "yuv420p.mkv", dropped, app.VIDEO[compatible][1])
    assert "Audio: aac" in app.file_info(dropped)
    # 10-bit HDR10 stays 10-bit HDR10 with H.265 GPU
    hevc_gpu = list(app.VIDEO)[7]
    hdr_in, hdr_out = d / "hdr10.mkv", d / "hdr10.mp4"
    subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=0.5",
                    "-vf", "setparams=color_trc=smpte2084:color_primaries=bt2020:colorspace=bt2020nc",
                    "-pix_fmt", "yuv420p10le", "-c:v", "libx265", "-x265-params", "log-level=error", hdr_in], check=True)
    app.compress_video(hdr_in, hdr_out, app.VIDEO[hevc_gpu][1])
    hdr_info = app.file_info(hdr_out)
    assert "hevc (Main 10)" in hdr_info and "yuv420p10le" in hdr_info and "smpte2084" in hdr_info, hdr_info

    if app.MAC:
        app.system.AGENT = d / "agents" / "x.plist"
        for on in (True, False, False):
            app.system.set_autostart(on)
            assert app.system.autostart_enabled() == on

    before = sorted(out.iterdir())
    (d / "x.pdf").write_bytes(b"%PDF")
    Image.new("I;16", (9, 9)).save(d / "16.png")
    for bad in ("x.pdf", "16.png", "missing.png"):
        try:
            app.compress_file(d / bad, out, webp, h264)
        except Exception:
            pass
        else:
            raise AssertionError(bad)
    assert sorted(out.iterdir()) == before, "no leftovers after an error"
print("OK")
