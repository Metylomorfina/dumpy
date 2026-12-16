"""python test_audio.py"""
import array
import math
import subprocess
import tempfile
import time
from pathlib import Path

import app
from audio import RATE, Track, stereo


def beep(track, when, level=.3, seconds=.1):
    tone = array.array("f", [level * math.sin(i / 8) for i in range(round(RATE * seconds))])
    track.write(stereo(tone, tone), when)


def decode(path):
    out = subprocess.check_output([app.FFMPEG, "-v", "error", "-i", path, "-map", "0:a", "-f", "f32le", "-ac", "2",
                                   "-ar", str(RATE), "-"])
    return array.array("f", out)[::2]


with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    # a frame larger than 5 MB, as on a 4K screen; the start time is the computer's uptime
    raw = d / "large.raw.mkv"
    subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "nullsrc=s=2560x1440:d=0.2:r=30",
                    "-vf", "noise=alls=100:allf=t", "-c:v", "libx264rgb", "-preset", "ultrafast", "-qp", "0",
                    "-output_ts_offset", "37000", raw], check=True)
    track = Track(d / "d.wav")
    track.start = 36999
    track.write(bytes(8 * RATE), 36999)
    track.file.close()
    for tracks in ([], [track]):
        copy = d / "copy.raw.mkv"
        copy.write_bytes(raw.read_bytes())
        out = app.convert_video(copy, next(iter(app.VIDEO)), tracks)
        info = subprocess.run([app.FFMPEG, "-i", out], capture_output=True, text=True).stderr
        assert "Duration: 00:00:00" in info, info
        out.unlink()
    raw.unlink()

    for i, (fmt, (ext, _)) in enumerate(app.VIDEO.items()):
        raw = d / "x.raw.mkv"
        now = time.perf_counter()
        video = now if i % 2 else time.time()  # as on macOS and as on Windows
        # the video starts at now - 2 and lasts 2 s
        subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x240:d=2:r=30",
                        "-c:v", "libx264rgb", "-qp", "0", "-output_ts_offset", f"{video - 2:.3f}", raw], check=True)
        early, late = Track(d / "a.wav"), Track(d / "b.wav")
        for t, ago in ((early, 2.7), (late, 1.5)):  # one source starts before the video, the other after
            ago += t.start - now  # starting FFmpeg above can take a second on a slow computer
            t.start -= ago
            t.wall_start -= ago
        beep(early, now - 1.75)  # 0.25 s into the video, with a gap without data before it
        beep(early, now - 1.0, .8)  # 1.0 s into the video, together with the other source: the sum exceeds the range
        beep(late, now - 1.0, .8)
        for t in (early, late):
            t.close()
            assert abs(t.frames / RATE - (time.perf_counter() - t.start)) < .05, "silence fills up to the end"
        out = app.convert_video(raw, fmt, [early, late])
        assert sorted(d.iterdir()) == [out], "sources are gone after a successful conversion"
        sound = decode(out)
        starts = []
        for i, v in enumerate(sound):
            if abs(v) > .1 and (not starts or i - starts[-1][1] > RATE // 10):
                starts.append([i, i])
            elif abs(v) > .1:
                starts[-1][1] = i
        assert len(starts) == 2 and all(abs(s[0] / RATE - t) < .03 for s, t in zip(starts, (.25, 1))), (fmt, starts)
        # -shortest may leave a few blocks of silence (85 ms each) after the picture, depending on FFmpeg's threads
        assert max(map(abs, sound)) <= 1.01 and -.1 < len(sound) / RATE - 2 < .5, (fmt, len(sound) / RATE)
        out.unlink()

    # a tiny first block of samples after trimming: FLAC used to refuse it
    subprocess.run([app.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x240:d=1:r=30",
                    "-c:v", "libx264rgb", "-qp", "0", "-output_ts_offset", "1000", raw], check=True)
    for samples in range(1, 20):
        t = Track(d / "tiny.wav")
        t.start = 1000 - (4096 - samples) / RATE
        t.write(bytes(8 * RATE * 2), t.start)
        t.file.close()
        copy = d / "tiny.raw.mkv"
        copy.write_bytes(raw.read_bytes())
        app.convert_video(copy, next(iter(app.VIDEO)), [t]).unlink()
    raw.unlink()

    # sound alone: both sources in one file, full length, sources deleted
    first, second = Track(d / "a.wav"), Track(d / "b.wav")
    for t in (first, second):
        t.start -= 2
    beep(first, first.start + .5)
    beep(second, first.start + 1.5)
    before = time.perf_counter() - first.start
    out = app.finish_recording(None, d / "x.raw.mkv", tempfile.TemporaryFile(), [first, second], None)
    assert sorted(d.iterdir()) == [out] and out.suffix == ".flac"
    sound = decode(out)
    assert abs(len(sound) / RATE - before) < .1
    for at in (.5, 1.5):
        assert max(map(abs, sound[int(at * RATE):int((at + .1) * RATE)])) > .25
        assert max(map(abs, sound[int((at + .2) * RATE):int((at + .4) * RATE)])) < .01
    out.unlink()
    broken = Track(d / "a.wav")
    broken.error = "no microphone"
    try:
        app.finish_recording(None, d / "x.raw.mkv", tempfile.TemporaryFile(), [broken], None)
    except RuntimeError as e:
        assert "no microphone" in str(e) and not list(d.iterdir())
    else:
        raise AssertionError("nothing recorded")

    t = Track(d / "clock.wav")
    for i in range(300):  # a device running 2% fast: sound must not drift away from the picture
        t.write(bytes(8 * 4896), t.start + i * .1)
        assert abs(t.frames / RATE - (i + 1) * .1) < .06, i
    t.file.close()
print("OK")
