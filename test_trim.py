"""python test_trim.py"""
import subprocess
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest import mock

import app
import trim
import ui

assert [trim.clock(t) for t in (0, 9.96, 59.96, 75.3, 3725)] == ["0:00.0", "0:10.0", "1:00.0", "1:15.3", "1:02:05.0"]
assert trim.place((2, 5), 0, -1, 10) == (0, 5) and trim.place((2, 5), 1, 99, 10) == (2, 10)
assert trim.place((2, 5), 0, 9, 10) == (5 - trim.SHORTEST, 5) and trim.place((2, 5), 1, 0, 10) == (2, 2 + trim.SHORTEST)


def ffmpeg(*args):
    return subprocess.run([app.FFMPEG, "-v", "error", "-y", *args], check=True, capture_output=True).stdout


def frames(path, pix_fmt, *seek):
    out = ffmpeg(*seek, "-i", path, "-map", "0:v", "-pix_fmt", pix_fmt, "-fps_mode", "passthrough", "-f", "framemd5", "-")
    return [line.split()[-1] for line in out.decode().splitlines() if not line.startswith("#")]


def sound(path, *seek):
    return len(ffmpeg(*seek, "-i", path, "-map", "0:a", "-f", "s16le", "-ar", "48000", "-ac", "1", "-")) / 96000


with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    out = d / "out"
    made = {}
    for name, args in {
        "recording.mkv": ["-pix_fmt", "gbrp", "-c:v", "libx264rgb", "-qp", "0", "-c:a", "flac"],
        "lossless.mkv": ["-pix_fmt", "yuv420p", "-c:v", "libx264", "-qp", "0", "-c:a", "flac"],
        "recording.webm": ["-pix_fmt", "gbrp", "-c:v", "libvpx-vp9", "-lossless", "1", "-cpu-used", "8", "-c:a", "libopus"],
        "phone.mov": ["-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac"],
        "hdr.mov": ["-pix_fmt", "yuv420p10le", "-c:v", "libx265", "-x265-params", "log-level=error", "-vf",
                    "setparams=color_trc=arib-std-b67:color_primaries=bt2020:colorspace=bt2020nc", "-tag:v", "hvc1", "-c:a", "aac"],
        "silent.avi": ["-pix_fmt", "yuv420p", "-c:v", "mpeg4", "-an"],
    }.items():
        src = made[name] = d / name
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x240:d=4:r=30", "-f", "lavfi", "-i", "sine=d=4:r=48000", *args, src)
        assert abs(app.video_length(src) - 4) < .1, name
        dst = app.trim_video(src, out, 1.5, 3)
        info = app.file_info(dst)
        assert abs(app.video_length(dst) - 1.5) < .1, (name, info)
        assert ("Audio: " in info) == (name != "silent.avi"), info
        if "Audio: " in info:
            assert abs(sound(dst) - 1.5) < .1, (name, sound(dst))
        if name in ("recording.mkv", "lossless.mkv", "recording.webm"):
            assert dst.suffix == src.suffix
            pix_fmt = "yuv420p" if name == "lossless.mkv" else "gbrp"
            assert frames(dst, pix_fmt) == frames(src, pix_fmt, "-ss", "1.5", "-t", "1.5"), name
            assert len(frames(dst, pix_fmt)) == 45, name
        else:
            assert dst.suffix == ".mp4" and ("Audio: aac" in info or name == "silent.avi"), info
        if name == "hdr.mov":
            assert "hvc1" in info and "yuv420p10le" in info and "arib-std-b67" in info, info
    for bad in ("missing.mp4", "note.txt"):
        (d / "note.txt").write_text("text")
        try:
            app.video_length(d / bad)
        except RuntimeError:
            pass
        else:
            raise AssertionError(bad)

    # the window, never shown
    root = tk.Tk()
    root.withdraw()
    saved = []
    window = trim.Trimmer(root, made["recording.mkv"], 4, [app.FFMPEG], app.NO_WINDOW, lambda *ends: saved.append(ends))
    folder = Path(window.folder.name)

    # everything fits on a small screen scaled to 150%
    with mock.patch.multiple(tk.Misc, winfo_screenheight=lambda s: 800), mock.patch.object(ui, "U", 1.5):
        small = trim.Trimmer(root, made["recording.mkv"], 4, [app.FFMPEG], app.NO_WINDOW, None)
    root.update_idletasks()
    assert small.u == 1.5 and small.window.winfo_reqheight() < 800 - 72, small.window.winfo_reqheight()
    small.window.destroy()

    def wait(condition):
        end = time.time() + 60
        while not condition():
            assert time.time() < end, (window.ready, window.shown, window.exact)
            root.update()
            time.sleep(.02)

    window.save()
    assert not saved, "nothing to cut off"
    wait(lambda: window.ready == 40 and window.shown == ("exact", 0))
    window.press(type("E", (), {"x": window.x(1.5)}))
    assert window.active == 0 and abs(window.ends[0] - 1.5) < .01 and window.shown == 15 + 1
    window.dragging = False
    wait(lambda: window.shown == ("exact", window.ends[0]))
    window.press(type("E", (), {"x": window.x(3.9)}))
    window.move(3)
    window.dragging = False
    assert window.active == 1 and window.ends[1] == 3
    window.save()
    assert len(saved) == 1 and abs(saved[0][0] - 1.5) < .01 and saved[0][1] == 3
    assert not folder.exists() and window.previews.poll() is not None
    root.destroy()
print("OK")
