"""python test_batch.py; the window is never shown"""
import subprocess
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path

from PIL import Image

import app
import batch
import lang
import presets
import ui

# format_label in both languages
for code in ("en", "pl"):
    lang.current = code
    for opt in (*app.IMAGE, *app.VIDEO):
        label = batch.format_label(opt)
        assert "—" in label and label.strip(), (code, opt, label)
        if code == "pl":
            assert "approx." not in label and " to " not in label, label
lang.current = "en"

assert batch.format_size(500) == "500 B"
assert batch.format_size(2500) == "2 KB"
assert batch.format_size(3_500_000) == "3.5 MB"
assert batch.format_size(1_500_000_000) == "1.50 GB"

# presets unit tests
norm = presets.normalize({"codec": "av1", "encoder": "gpu", "mode": "crf", "crf": 99, "bitrate": -5,
                          "container": ".mp4", "audio": "copy", "subtitles": True})
assert norm["encoder"] == "cpu" and norm["crf"] == 51 and norm["bitrate"] == 1 and not norm["subtitles"], norm
assert presets.describe({"codec": "h265", "encoder": "gpu", "mode": "bitrate", "bitrate": 12, "container": ".mkv"}) == \
    "H.265 GPU, 12 Mb/s, MKV"
assert presets.estimate({"codec": "h265", "encoder": "gpu", "mode": "bitrate", "bitrate": 10}) == \
    ("approx. −96%", "small", "0.5–1×")
assert presets.estimate({"codec": "av1", "encoder": "cpu", "mode": "crf", "crf": 24}) == \
    ("approx. −98%", "small", "6–9×")
assert presets.estimate({"codec": "h264", "encoder": "cpu", "mode": "crf", "crf": 0}) == \
    ("approx. −75%", "none", "1–2×")
ext, attempts = presets.build_attempts(
    {"codec": "h265", "encoder": "gpu", "mode": "bitrate", "bitrate": 10, "container": ".mkv",
     "audio": "copy", "subtitles": True},
    "Video: hevc, yuv420p10le\nAudio: truehd", mac=True)
assert ext == ".mkv" and "hevc_videotoolbox" in attempts[0] and "p010le" in attempts[0] and "-c:s" in attempts[0], attempts
ext_win, attempts_win = presets.build_attempts(
    {"codec": "h265", "encoder": "gpu", "mode": "crf", "crf": 23, "container": ".mp4", "audio": "aac"},
    "Video: h264, yuv420p", mac=False, linux=False)
assert ext_win == ".mp4" and any("hevc_nvenc" in a for a in attempts_win) and any("libx265" in a for a in attempts_win)
ext_lin, attempts_lin = presets.build_attempts(
    {"codec": "h265", "encoder": "gpu", "mode": "crf", "crf": 23, "container": ".mp4", "audio": "aac"},
    "Video: h264, yuv420p", mac=False, linux=True)
assert ext_lin == ".mp4" and any("hevc_vaapi" in a for a in attempts_lin) and any("libx265" in a for a in attempts_lin)

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    sub = d / "sub"
    sub.mkdir()
    hidden = d / ".hidden"
    hidden.mkdir()
    out = d / "out"

    im = Image.effect_noise((120, 90), 80).convert("RGB")
    im.save(d / "a.png", compress_level=0)
    im.save(d / "b.jpg", quality=40)
    im.save(sub / "c.bmp")
    im.save(hidden / "secret.png")
    (d / "note.txt").write_text("hello")
    (d / "temp.raw.mkv").write_bytes(b"raw")
    (d / "broken.png").write_bytes(b"not an image")

    # collect_files: non-recursive vs recursive, hidden/raw/unsupported ignored, deduplicated
    top_only = batch.collect_files([d / "a.png"], [d], False, app.VIDEO_FILES)
    assert [p.name for p in top_only] == ["a.png", "b.jpg", "broken.png"], top_only
    recursive = batch.collect_files([], [d], True, app.VIDEO_FILES)
    assert [p.name for p in recursive] == ["a.png", "b.jpg", "broken.png", "c.bmp"], recursive

    # BatchWindow end-to-end (window stays withdrawn)
    root = tk.Tk()
    root.withdraw()
    ui.setup(root)
    closed = []
    win = batch.BatchWindow(
        root, app.IMAGE, app.VIDEO, app.VIDEO_FILES,
        next(iter(app.IMAGE)), next(iter(app.VIDEO)), str(out),
        app.compress_file_result, on_close=lambda: closed.append(True))

    assert win.start_btn.disabled and win.clear_btn.disabled
    win.picked_folders.append(d)
    win.refresh_files()
    assert len(win.files) == 4 and not win.start_btn.disabled

    # toggle subfolders off -> 3 files, back on -> 4 files
    win.subfolders.set(False)
    win.refresh_files()
    assert len(win.files) == 3
    win.subfolders.set(True)
    win.refresh_files()
    assert len(win.files) == 4

    # switch image format to AVIF 80 and back to WebP lossless
    avif80 = list(app.IMAGE)[2]
    webp = list(app.IMAGE)[0]
    win.set_image_format(avif80)
    assert win.image_fmt == avif80
    win.set_image_format(webp)
    assert win.image_fmt == webp

    def wait(condition, timeout=30):
        end = time.time() + timeout
        while not condition():
            assert time.time() < end, (win.running, win.stats, win.status["text"])
            root.update()
            time.sleep(0.02)

    win.start_or_stop()
    assert win.running
    wait(lambda: not win.running)

    # a.png and c.bmp compressed to WebP; b.jpg skipped (larger in lossless WebP); broken.png failed
    assert win.stats["compressed"] == 2, win.stats
    assert win.stats["skipped"] == 1, win.stats
    assert win.stats["errors"] == 1, win.stats
    assert win.progress.value == 1.0 and win.percent["text"] == "100%"
    assert (out / "a.webp").is_file() and (out / "c.webp").is_file()
    assert (d / "a.png").is_file() and (sub / "c.bmp").is_file(), "originals must remain"
    rows = [win.listbox.get(i) for i in range(win.listbox.size())]
    assert rows[0].startswith("✓ ") and rows[1].startswith("– ") and rows[2].startswith("✗ ") and rows[3].startswith("✓ "), rows

    # test cancellation between files
    gate = threading.Event()
    started = threading.Event()

    def slow_compress(src, folder, img_fmt, vid_fmt, on_progress=None, cancel=None):
        started.set()
        if on_progress:
            on_progress(0.5)
        gate.wait(5)
        return "compressed", f"{src.name}: ok", 1000, 500

    win.compress_fn = slow_compress
    win.start_or_stop()
    wait(lambda: started.is_set())
    win.start_or_stop()  # request stop
    assert win.cancel.is_set()
    gate.set()
    wait(lambda: not win.running)
    assert win.stats["done"] == 1 and "Stopped after 1/4" in win.status["text"], (win.stats, win.status["text"])

    # real video progress reporting & mid-video cancellation
    vid = d / "clip.mkv"
    subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:d=3:r=30",
                    "-c:v", "libx264rgb", "-qp", "0", vid], check=True)
    seen = []
    compatible = next(k for k in app.VIDEO if "compatible" in k)
    outcome, summary, before, after = app.compress_file_result(
        vid, out, webp, compatible, on_progress=seen.append)
    assert outcome == "compressed" and seen and max(seen) > 0, (outcome, seen)

    # mid-video cancellation leaves no partial file
    cancel_ev = threading.Event()
    before_files = set(out.iterdir())
    try:
        app.compress_file_result(
            vid, out, webp, list(app.VIDEO)[2],  # slow preset so it can be cancelled mid-encode
            on_progress=lambda _: cancel_ev.set(), cancel=cancel_ev)
    except app.Cancelled:
        pass
    else:
        assert cancel_ev.is_set(), "expected cancellation"
    assert set(out.iterdir()) == before_files, "partial file must be removed on cancel"

    # custom video preset compression (H.265 CPU CRF in MKV)
    custom_spec = {"codec": "h265", "encoder": "cpu", "mode": "crf", "crf": 26, "container": ".mkv",
                   "audio": "none", "subtitles": True}
    outcome, summary, before, after = app.compress_file_result(vid, out, webp, custom_spec)
    assert outcome == "compressed" and ".mkv" in summary and after < before, (outcome, summary)

    # custom preset UI: configure, save, select, delete
    saved_presets = []
    win.on_presets_changed = lambda p: saved_presets.append(dict(p))
    win.toggle_custom()
    assert win.custom_open and isinstance(win.video_fmt, dict)
    win.c_codec.set("h265")
    win.c_container.set(".mkv")
    win.c_subtitles.set(True)
    win.c_mode.set("bitrate")
    win.c_bitrate = 8
    win.on_custom_changed()
    win.preset_name.set("My 4K MKV")
    win.save_custom_preset()
    assert "My 4K MKV" in win.custom_presets and saved_presets[-1]["My 4K MKV"]["bitrate"] == 8
    headers = [item[0] for item in win.video_items() if item and item[1] is None]
    assert headers == ["H.264", "H.265 (HEVC)", "AV1 / VP9", "Saved presets"], headers
    img_headers = [item[0] for item in win.image_items() if item and item[1] is None]
    assert img_headers == ["WebP (lossless)", "AVIF (smallest files)"], img_headers
    win.set_video_format(list(app.VIDEO)[0])
    assert not win.custom_open and isinstance(win.video_fmt, str)
    win.select_custom_preset("My 4K MKV")
    assert win.active_custom_name == "My 4K MKV" and isinstance(win.video_fmt, dict)
    win.delete_custom_preset()
    assert "My 4K MKV" not in win.custom_presets and win.active_custom_name is None

    win.clear_files()
    assert not win.files and win.start_btn.disabled

    win.close()
    assert closed == [True]
    root.destroy()

print("OK")
