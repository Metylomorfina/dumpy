"""Screenshots and screen recordings saved straight to space-saving formats (Windows, macOS, Linux)."""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

import imageio_ffmpeg
import pillow_heif
from PIL import Image, ImageGrab

import audio
import batch
import editor
import lang
import metadata
import presets
import system
import trim
import ui
import update
from corner import Corner
from lang import tr, tr_option

pillow_heif.register_heif_opener()

MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
FFMPEG = (shutil.which("ffmpeg") if LINUX else None) or imageio_ffmpeg.get_ffmpeg_exe()
if MAC:
    from menubar import MenuBar, activate, mouse_screen
elif LINUX:
    from tray import MenuBar
else:
    from overlay import Overlay
    from tray import MenuBar
NO_WINDOW = 0 if (MAC or LINUX) else subprocess.CREATE_NO_WINDOW
# background conversion runs at low priority so that it does not slow the computer down
NICE = ["nice", "-n", "10"] if (MAC or LINUX) else []
LOW_PRIORITY = 0 if (MAC or LINUX) else subprocess.BELOW_NORMAL_PRIORITY_CLASS
CONFIG = Path.home() / ".dumpy.json"

# Estimates measured on a 4096×2560 screen (macOS, i7-9750H): screenshots relative to PNG, recordings to
# the raw file, time as a multiple of the recording's length.
# Pillow's AVIF quality=100 is not lossless, and true lossless AVIF comes out larger than WebP.
IMAGE = {
    "WebP: approx. −45 to −65%, lossless": (".webp", {"lossless": True, "quality": 80, "method": 4}),
    "AVIF 95: approx. −80 to −90%, loss not visible": (".avif", {"quality": 95, "subsampling": "4:4:4"}),
    "AVIF 80: approx. −90 to −99%, loss small": (".avif", {"quality": 80, "subsampling": "4:4:4"}),
}
# without these, players guess the conversion from RGB wrong and colors shift
COLORS = " -colorspace bt709 -color_primaries bt709 -color_trc bt709"
VIDEO = {
    "H.264 fast (MKV): approx. −75%, lossless, time 1–2×": (
        ".mkv", "-c:v libx264rgb -preset veryfast -qp 0"),
    "H.264 strong (MKV): approx. −80 to −85%, lossless, time 2–4×": (
        ".mkv", "-c:v libx264rgb -preset slow -qp 0"),
    "H.264 max (MKV): approx. −90%, lossless, time 4–7×": (
        ".mkv", "-c:v libx264rgb -preset veryslow -qp 0"),
    "VP9 (WebM): approx. −60%, lossless, time 1–2×": (
        ".webm", "-c:v libvpx-vp9 -lossless 1 -pix_fmt gbrp -row-mt 1 -tile-columns 3 "
                 "-deadline realtime -cpu-used 5"),
    "AV1 (MP4): approx. −98%, loss small, time 6–9×": (
        ".mp4", "-c:v libaom-av1 -pix_fmt yuv420p -crf 24 -b:v 0 -cpu-used 6 -row-mt 1 -tiles 4x2" + COLORS),
    # plays everywhere; yuv420p needs an even width and height
    "H.264 compatible (MP4): approx. −97%, loss small, time 1×": (
        ".mp4", "-vf crop=trunc(iw/2)*2:trunc(ih/2)*2 -c:v libx264 -pix_fmt yuv420p -preset veryfast -crf 20 "
                "-movflags +faststart" + COLORS),
    "H.264 GPU (MP4): approx. −92%, loss small, time 0.5–1×": (
        ".mp4", "-vf crop=trunc(iw/2)*2:trunc(ih/2)*2 -c:v gpu -pix_fmt nv12 -movflags +faststart" + COLORS),
    "H.265 GPU (MP4): approx. −95%, loss small, time 0.5–1×": (
        ".mp4", "-vf crop=trunc(iw/2)*2:trunc(ih/2)*2 -c:v gpu_hevc -movflags +faststart" + COLORS),
}
# What encode() tries in place of "gpu" / "gpu_hevc" / "gpu_hevc10", in this order. The processor comes last: the card
# may be missing, have an old driver or not accept the size (NVIDIA: H.264 up to 4096 pixels wide).
# Intel Macs have no constant quality; 15 Mb/s (H.264) and 10 Mb/s (H.265) are enough for 4K.
GPU = [*(["h264_videotoolbox -b:v 15M"] if MAC else [
    "h264_vaapi -qp 21 -profile:v high"] if LINUX else [
    "h264_nvenc -preset p4 -tune hq -rc vbr -cq 21 -b:v 0 -profile:v high",
    "h264_qsv -global_quality 21 -profile:v high",
    "h264_amf -rc cqp -qp_i 21 -qp_p 21 -profile:v high"]), "libx264 -preset veryfast -crf 20"]
GPU_HEVC = [*(["hevc_videotoolbox -pix_fmt nv12 -b:v 10M -tag:v hvc1"] if MAC else [
    "hevc_vaapi -qp 23 -tag:v hvc1"] if LINUX else [
    "hevc_nvenc -pix_fmt nv12 -preset p4 -tune hq -rc vbr -cq 23 -b:v 0 -tag:v hvc1",
    "hevc_qsv -pix_fmt nv12 -global_quality 23 -tag:v hvc1",
    "hevc_amf -pix_fmt nv12 -rc cqp -qp_i 23 -qp_p 23 -tag:v hvc1"]),
    "libx265 -pix_fmt yuv420p -preset fast -crf 22 -tag:v hvc1 -x265-params log-level=error",
    "libx264 -pix_fmt yuv420p -preset veryfast -crf 20"]  # HEVC encoders refuse tiny (<64 px) areas
GPU_HEVC10 = [*(["hevc_videotoolbox -profile:v main10 -pix_fmt p010le -b:v 10M -tag:v hvc1"] if MAC else [
    "hevc_vaapi -profile:v main10 -qp 23 -tag:v hvc1"] if LINUX else [
    "hevc_nvenc -profile:v main10 -pix_fmt p010le -preset p4 -tune hq -rc vbr -cq 23 -b:v 0 -tag:v hvc1",
    "hevc_qsv -profile:v main10 -pix_fmt p010le -global_quality 23 -tag:v hvc1",
    "hevc_amf -profile:v main10 -pix_fmt p010le -rc cqp -qp_i 23 -qp_p 23 -tag:v hvc1"]),
    "libx265 -pix_fmt yuv420p10le -preset fast -crf 22 -tag:v hvc1 -x265-params log-level=error"]
WITHOUT_GPU = set()  # files that were to be encoded by the graphics card, but the processor had to do it
VIDEO_FILES = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".mpg", ".mpeg", ".ts", ".mts"}


def english_option(name):
    """Versions up to 1.1 saved format names in Polish."""
    for polish, english in (
            ("ok. ", "approx. "), (" do ", " to "), ("bez strat", "lossless"), ("strata niewidoczna", "loss not visible"),
            ("strata mała", "loss small"), ("czas ", "time "), ("szybki", "fast"), ("mocny", "strong"),
            ("maks.", "max")):
        name = name.replace(polish, english)
    return name


def load_config():
    cfg = {"image": next(iter(IMAGE)), "video": next(iter(VIDEO)),
           "folder": str(Path.home() / "Pictures" / "Dumpy"),
           "hotkeys": dict(system.DEFAULT_HOTKEYS),
           "system_audio": audio.SYSTEM_AUDIO, "microphone": False, "language": lang.system_language(),
           "monitor": "",  # the corner's monitor, empty = main
           "custom_presets": {}}
    try:
        saved = json.loads(CONFIG.read_text("utf-8"))
        for key, valid in (("image", IMAGE), ("video", VIDEO), ("folder", None), ("monitor", None)):
            value = saved.get(key)
            if valid and isinstance(value, str):
                value = english_option(value)
            if isinstance(value, str) and value and (valid is None or value in valid):
                cfg[key] = value
        for key in ("system_audio", "microphone"):
            if isinstance(saved.get(key), bool):
                cfg[key] = saved[key]
        if saved.get("language") in lang.LANGUAGES:
            cfg["language"] = saved["language"]
        if isinstance(saved.get("custom_presets"), dict):
            cfg["custom_presets"] = {k.strip(): presets.normalize(v) for k, v in saved["custom_presets"].items()
                                     if isinstance(k, str) and k.strip() and isinstance(v, dict)}
        hotkeys = {k: c for k, c in saved.get("hotkeys", {}).items()
                   if k in cfg["hotkeys"] and system.valid_combo(c)}
        if len(set(hotkeys.values())) == len(hotkeys):
            # an action added in a newer version must not take over a shortcut set by the user
            free = [c for c in cfg["hotkeys"].values() if c not in hotkeys.values()]
            for k, default in cfg["hotkeys"].items():
                if k not in hotkeys:
                    hotkeys[k] = free.pop(free.index(default) if default in free else 0)
            cfg["hotkeys"] = {k: hotkeys[k] for k in cfg["hotkeys"]}
    except (OSError, ValueError, AttributeError):
        pass
    return cfg


def lossless(formats, chosen):
    """The chosen format if it is lossless, otherwise the first lossless one."""
    return chosen if "lossless" in chosen else next(iter(formats))


def new_path(folder, ext):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    return folder / (datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")[:-3] + ext)


def save_image(im, folder, fmt):
    ext, options = IMAGE[fmt]
    dst = new_path(folder, ext)
    icc = im.info.get("icc_profile")
    try:
        im.save(dst, icc_profile=icc, **options)
    except Exception:  # e.g. WebP is limited to 16383 px: a PNG is better than a lost screenshot
        dst.unlink(missing_ok=True)
        dst = dst.with_suffix(".png")
        im.save(dst, icc_profile=icc)
    return dst


class Cancelled(Exception):
    """Raised when a background encode is cancelled by the user."""


def parse_duration(info):
    found = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    return int(found[1]) * 3600 + int(found[2]) * 60 + float(found[3]) if found else 0.0


def encode_attempts(src, dst, attempts, inputs=None, duration=0, on_progress=None, cancel=None, gpu=False):
    returncode, stderr = 1, ""
    for attempt in attempts:
        if cancel and cancel.is_set():
            dst.unlink(missing_ok=True)
            raise Cancelled
        cmd = [*NICE, FFMPEG, "-v", "error", "-y", *(inputs or ["-i", src]), "-fps_mode", "passthrough", *attempt]
        if LINUX and any("_vaapi" in str(tok) for tok in attempt):
            va_dev = "/dev/dri/renderD128"
            if Path(va_dev).exists():
                idx = cmd.index("-i")
                cmd[idx:idx] = ["-vaapi_device", va_dev]
            if "-vf" in cmd:
                vf_i = cmd.index("-vf") + 1
                if "hwupload" not in str(cmd[vf_i]):
                    fmt = "p010le" if "main10" in attempt else "nv12"
                    cmd[vf_i] = f"{cmd[vf_i]},format={fmt},hwupload"
        if on_progress is None and cancel is None:
            r = subprocess.run([*cmd, dst], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                               creationflags=NO_WINDOW | LOW_PRIORITY)
            returncode, stderr = r.returncode, r.stderr
        else:
            proc = subprocess.Popen(
                [*cmd, "-progress", "pipe:1", "-nostats", dst], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, errors="replace", creationflags=NO_WINDOW | LOW_PRIORITY)
            err_chunks = []
            reader = threading.Thread(target=lambda: err_chunks.append(proc.stderr.read()), daemon=True)
            reader.start()
            try:
                for line in proc.stdout:
                    if cancel and cancel.is_set():
                        proc.kill()
                        break
                    if on_progress and duration > 0 and line.startswith("out_time_us="):
                        val = line.split("=", 1)[1].strip()
                        if val.lstrip("-").isdigit():
                            on_progress(max(0.0, min(0.99, int(val) / (duration * 1e6))))
            finally:
                proc.wait()
                reader.join(timeout=2)
            if cancel and cancel.is_set():
                dst.unlink(missing_ok=True)
                raise Cancelled
            returncode, stderr = proc.returncode, "".join(err_chunks)
        if not returncode:
            break
    if returncode:
        dst.unlink(missing_ok=True)
        raise RuntimeError(tr("Conversion failed, the original stays: {}").format(src) + "\n" + stderr[-500:])
    (WITHOUT_GPU.add if gpu and any(c in attempt for c in ("libx264", "libx265")) else WITHOUT_GPU.discard)(dst)


def encode(src, dst, args, inputs=None, duration=0, on_progress=None, cancel=None):
    codecs = {"gpu": GPU, "gpu_hevc": GPU_HEVC, "gpu_hevc10": GPU_HEVC10}
    gpu = next((key for key in codecs if key in args), None)
    # only the codec name is replaced, the remaining arguments are the same for every card
    attempts = [[part for arg in args for part in (codec.split() if arg == gpu else [arg])]
                for codec in (codecs[gpu] if gpu else [""])]
    if "-tiles" in args:  # faster, but the encoder refuses small frames
        tiles = args.index("-tiles")
        attempts.append(args[:tiles] + args[tiles + 2:])
    encode_attempts(src, dst, attempts, inputs=inputs, duration=duration, on_progress=on_progress, cancel=cancel,
                    gpu=bool(gpu))


AUDIO = {".mkv": ["-c:a", "flac", "-sample_fmt", "s16"], ".webm": ["-c:a", "libopus", "-b:a", "192k"],
         ".mp4": ["-c:a", "aac", "-b:a", "256k"]}


def first_frame_time(raw):
    # "start" in the file info can be missing when frames are large
    first = subprocess.run([FFMPEG, "-v", "error", "-copyts", "-i", raw, "-map", "0:v", "-frames:v", "1", "-c", "copy",
                            "-f", "framecrc", "-"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           errors="replace", creationflags=NO_WINDOW).stdout
    scale = re.search(r"#tb 0: (\d+)/(\d+)", first)
    return int(first.splitlines()[-1].split(",")[2]) * int(scale[1]) / int(scale[2])


def mix_audio(tracks, begin, first_input, end=""):
    """FFmpeg (inputs, arguments) that mix the tracks into one, starting at the time begin."""
    inputs, filters = [], []
    for i, track in enumerate(tracks, first_input):
        inputs += ["-ignore_length", "1", "-i", track.path]
        skip = min(begin - track.start, begin - track.wall_start, key=abs)  # the clocks are years apart
        filters.append(f"[{i}:a]" + (f"atrim=start={skip:.6f},asetpts=PTS-STARTPTS" if skip > 0 else
                                     f"adelay=delays={-skip * 1000:.3f}:all=1") + f"[a{i}]")
    mix = "".join(f"[a{i}]" for i in range(first_input, first_input + len(tracks)))
    # limiter only for two sources, because only their sum can exceed the range;
    # FLAC fails if the first block has fewer than 16 samples
    filters.append(mix + (f"amix=inputs={len(tracks)}:normalize=0,alimiter=limit=0.97:level=0" if len(tracks) > 1
                          else "anull") + end + ",asetnsamples=4096:p=0[a]")
    return inputs, ["-filter_complex", ";".join(filters), "-map", "[a]"]


def convert_video(raw, fmt, tracks=()):
    """Deletes the raw recording and sound only after a successful conversion."""
    ext, args = VIDEO[fmt]
    dst = raw.with_name(raw.name.removesuffix(".raw.mkv") + ext)
    inputs, sound = [], []
    if tracks:
        # with apad the video is always the shortest stream, so sound never cuts it
        inputs, mix = mix_audio(tracks, first_frame_time(raw), 1, ",apad")
        sound = [*mix, "-map", "0:v", "-shortest", *AUDIO[ext]]
    filters = "-vf setpts=PTS-STARTPTS"
    args = args.replace("-vf ", filters + ",") if "-vf " in args else f"{filters} {args}"
    encode(raw, dst, [*args.split(), *sound], ["-i", raw, *inputs])
    raw.unlink()
    for track in tracks:
        track.path.unlink()
    return dst


def convert_audio(raw, tracks):
    """A recording of sound alone. Deletes the raw sound only after a successful conversion."""
    dst = raw.with_name(raw.name.removesuffix(".raw.mkv") + ".flac")
    inputs, mix = mix_audio(tracks, tracks[0].start, 0)
    encode(tracks[0].path, dst, [*mix, *AUDIO[".mkv"]], inputs)
    for track in tracks:
        track.path.unlink()
    return dst


SAVING = set()  # name prefixes of recordings that are not finished yet


def check_dropped(src):
    # the raw recording has no sound in it, and a file still being written would give a cut-off result
    if src.name.startswith(tuple(SAVING)):
        raise RuntimeError(tr("{}: this recording is still being saved, try again in a moment").format(src.name))
    if not src.is_file():
        raise RuntimeError(tr("This is not a file: {}").format(src))


# files that can hold the sound as it is; other codecs go to .mka, and uncompressed sound is packed into FLAC
SOUND_FILES = {"aac": ".m4a", "alac": ".m4a", "mp3": ".mp3", "opus": ".opus", "vorbis": ".ogg", "flac": ".flac"}


def extract_sound(src, folder):
    """Saves the first sound track of a dropped file without encoding it again. Returns a summary."""
    check_dropped(src)
    codec = re.search(r"Stream #0:\d+.*?: Audio: (\w+)", file_info(src))
    if not codec:
        raise RuntimeError(tr("{}: there is no sound in this file").format(src.name))
    raw = codec[1].startswith("pcm_")
    dst = reserve_path(folder, src.stem, ".flac" if raw else SOUND_FILES.get(codec[1], ".mka"))
    encode(src, dst, ["-map", "0:a:0", "-c:a", "flac" if raw else "copy"])
    return f"{dst.name}: {dst.stat().st_size / 1e6:.2f} MB"


def file_info(src):
    return subprocess.run([FFMPEG, "-hide_banner", "-i", src], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          errors="replace", creationflags=NO_WINDOW).stderr


def video_length(src):
    """Seconds; an error if the dropped file is not a video."""
    check_dropped(src)
    info = file_info(src)
    found = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    if src.suffix.lower() not in VIDEO_FILES or "Video: " not in info or not found:
        raise RuntimeError(tr("{}: this is not a video").format(src.name))
    return int(found[1]) * 3600 + int(found[2]) * 60 + float(found[3])


def trim_video(src, folder, start, end):
    """Saves a part of a dropped video. Encodes again, because copying can only start at a key frame, seconds away,
    and copied sound would keep a part that was cut off."""
    picture = re.search(r"Video: .*", file_info(src))[0]
    ext = src.suffix.lower()
    if re.search(r", (gbr|rgb|bgr)", picture) or "High 4:4:4 Predictive" in picture:  # lossless, also what Dumpy records
        if ext == ".webm":
            args = next(args for kind, args in VIDEO.values() if kind == ".webm")
        else:
            ext, args = next(iter(VIDEO.values()))
            if "High 4:4:4 Predictive), yuv" in picture:
                args = args.replace("libx264rgb", "libx264")
    elif re.search(r"yuv\w+1[02]le", picture):  # HDR from a phone needs more than 8 bits
        ext, args = ".mp4", "-c:v libx265 -pix_fmt yuv420p10le -preset fast -crf 18 -tag:v hvc1 -x265-params log-level=error"
    else:
        ext, args = ".mp4", VIDEO[next(name for name in VIDEO if "compatible" in name)][1]
        args = args.replace(COLORS, "").replace("-crf 20", "-crf 18")
    dst = reserve_path(folder, src.stem, ext)
    encode(src, dst, ["-map", "0:V:0", "-map", "0:a?", *args.split(), *AUDIO[ext]],
           ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", src])
    return dst


def remove_metadata(src, folder):
    """Saves a copy of a dropped file without location, camera and dates; the picture and sound stay identical."""
    check_dropped(src)
    dst = reserve_path(folder, src.stem, src.suffix.lower())
    try:
        if src.suffix.lower() in VIDEO_FILES:
            # only picture, sound and subtitles: phones add separate tracks with location
            encode(src, dst, ["-map", "0:V", "-map", "0:a?", "-map", "0:s?", "-c", "copy", "-map_metadata", "-1",
                              "-map_metadata:s", "-1", "-fflags", "+bitexact"])
        elif not metadata.clean(src, dst):
            raise ValueError
    except (OSError, ValueError, LookupError):
        dst.unlink(missing_ok=True)
        raise RuntimeError(tr("{}: cannot remove metadata from this file (works with JPG, PNG, WebP, HEIC, AVIF "
                              "and videos)").format(src.name))
    return tr("{}: saved without metadata").format(dst.name)


def compress_file_result(src, folder, image_fmt, video_fmt, on_progress=None, cancel=None):
    """Compresses a file into the folder and never touches the original.
    Returns (outcome, summary, before_bytes, after_bytes) where outcome is 'compressed' or 'skipped'."""
    check_dropped(src)
    is_video = src.suffix.lower() in VIDEO_FILES
    custom_video = is_video and isinstance(video_fmt, dict)
    if custom_video:
        info = file_info(src)
        ext, attempts = presets.build_attempts(video_fmt, info, MAC)
    else:
        ext, options = VIDEO[video_fmt] if is_video else IMAGE[image_fmt]
    dst = reserve_path(folder, src.stem, ext)
    heic, note = False, ""
    try:
        if custom_video:
            size_cap = str(src.stat().st_size)
            encode_attempts(src, dst, [[*a, "-fs", size_cap] for a in attempts],
                            duration=parse_duration(info), on_progress=on_progress, cancel=cancel,
                            gpu=presets.normalize(video_fmt)["encoder"] == "gpu")
        elif is_video:
            compress_video(src, dst, options, on_progress=on_progress, cancel=cancel)
        else:
            heic, bits = compress_image(src, dst, options)
            if bits > 8:
                note = tr(", color {}→8 bits").format(bits)
        if dst in WITHOUT_GPU:
            note = tr(", without the graphics card")
        before, after = src.stat().st_size, dst.stat().st_size
    except BaseException:
        dst.unlink(missing_ok=True)
        raise
    if after >= before and not heic:  # HEIC is also converted for compatibility, not only for size
        dst.unlink()
        return "skipped", tr("{}: would be larger in this format, keeping the original").format(src.name), before, before
    summary = f"{dst.name}: {before / 1e6:.2f} → {after / 1e6:.2f} MB ({100 * after / before - 100:+.0f}%{note})".replace("(-", "(−")
    return "compressed", summary, before, after


def compress_file(src, folder, image_fmt, video_fmt):
    """Compresses a dropped file into the folder and never touches the original. Returns a summary."""
    return compress_file_result(src, folder, image_fmt, video_fmt)[1]


def reserve_path(folder, stem, ext):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        dst = folder / (stem + (f" ({n})" if n > 1 else "") + ext)
        try:
            dst.touch(exist_ok=False)  # never overwrites, even when two files are processed in parallel
            return dst
        except FileExistsError:
            n += 1


def compress_image(src, dst, options):
    """Returns (whether the source is HEIC, color depth of the source)."""
    with Image.open(src) as im:
        frames = getattr(im, "n_frames", 1)
        if im.mode not in ("1", "L", "LA", "P", "RGB", "RGBA") or "16" in str(im.tile) \
                or (im.format == "TIFF" and frames > 1):
            raise RuntimeError(tr(
                "{}: a 16-bit, CMYK or multi-page image would lose data, skipping").format(src.name))
        im.save(dst, icc_profile=im.info.get("icc_profile"), exif=im.info.get("exif") or b"",
                save_all=frames > 1 and im.format in ("GIF", "PNG", "WEBP", "AVIF"), **options)
        return im.format == "HEIF", im.info.get("bit_depth", 8)


def compress_video(src, dst, args, on_progress=None, cancel=None):
    info = file_info(src)
    if not re.search(r"Video: [^\n]*?, (gbr|rgb|bgr|argb|abgr|pal8)", info):
        # ordinary videos are YUV, converting to RGB would change the pixels; they also keep their own color space
        args = args.replace("libx264rgb", "libx264").replace("-pix_fmt gbrp ", "").replace(COLORS, "")
    if "gpu_hevc" in args and re.search(r"yuv\w+1[02]le", info):  # keep 10-bit HDR intact
        args = args.replace("gpu_hevc", "gpu_hevc10")
    audio = ["-c:a", "libopus", "-b:a", "192k"] if dst.suffix == ".webm" else ["-c:a", "copy"]
    if dst.suffix == ".mp4" and any(codec != "aac" for codec in re.findall(r": Audio: (\w+)", info)):
        audio = AUDIO[".mp4"]  # many players cannot open FLAC or Opus in MP4
    # -fs: once the result reaches the original's size there is no point in encoding further (compress_file rejects it)
    encode(src, dst, ["-map", "0:V:0", "-map", "0:a?", *args.split(), *audio,
                      "-fs", str(src.stat().st_size)],
           duration=parse_duration(info), on_progress=on_progress, cancel=cancel)


def start_recording(raw, log, area=None):
    """area: (x, y, width, height) in pixels, or None for everything."""
    if LINUX:
        if os.environ.get("WAYLAND_DISPLAY"):
            import screencast_linux
            return screencast_linux.start_recording(raw, log, area, FFMPEG)
        display = os.environ.get("DISPLAY", ":0")
        source = ["-f", "x11grab", "-framerate", "30", "-i", display]
        if area:
            x, y, width, height = area
            source = ["-f", "x11grab", "-framerate", "30", "-video_size", f"{width}x{height}",
                      "-i", f"{display}+{x},{y}"]
        return subprocess.Popen(
            [FFMPEG, "-v", "error", "-y", "-copyts", *source, "-c:v", "libx264rgb", "-preset", "ultrafast",
             "-qp", "0", raw],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
    # shortcut: macOS records only the main screen, add a choice when someone needs it
    source = (["-f", "avfoundation", "-pixel_format", "bgr0", "-capture_cursor", "1",
               "-framerate", "30", "-i", "Capture screen 0:none"] if MAC else
              ["-f", "gdigrab", "-framerate", "30", "-i", "desktop"])
    crop = []
    if area:
        x, y, width, height = area
        if MAC:
            crop = ["-vf", f"crop={width}:{height}:{x}:{y}"]
        else:
            source[2:2] = ["-offset_x", str(x), "-offset_y", str(y), "-video_size", f"{width}x{height}"]
    return subprocess.Popen(
        [FFMPEG, "-v", "error", "-y", "-copyts", *source, *crop, "-c:v", "libx264rgb", "-preset", "ultrafast",
         "-qp", "0", raw],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log, creationflags=NO_WINDOW)


class App:
    def __init__(self, root, clicks):
        self.root = root
        self.cfg = load_config()
        lang.current = self.cfg["language"]
        self.pool = ThreadPoolExecutor(2)  # on exit Python waits for pending saves to finish
        self.results = queue.Queue()
        self.pending = 0
        self.rec = None
        self.recordings = False  # the two capture tiles: recordings or screenshots, as in the last opened tab
        self.shooting = False
        self.release = None  # a newer release, if found
        self.updating = False
        self.batch_window = None
        self.update_results = queue.Queue()
        self.clicks = clicks  # menu and hotkeys, handled by tick
        self.actions = {
            "full": lambda: self.shoot(self.grab_full), "region": lambda: self.shoot(self.grab_region),
            "record": self.toggle_recording, "record_sound": lambda: self.toggle_recording(sound_only=True),
            "full_lossless": lambda: self.shoot(self.grab_full, True),
            "region_lossless": lambda: self.shoot(self.grab_region, True),
            "record_lossless": lambda: self.toggle_recording(True),
            "record_region": self.record_region, "record_region_lossless": lambda: self.record_region(True),
            "batch": self.open_batch,
            "settings": self.show_window,
            "update": self.update_clicked, "microphone_denied": self.microphone_denied, "quit": self.close}

        root.title("Dumpy")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.hide_window)
        root.bind("<KeyPress>", self.capture_key)
        root.bind("<FocusOut>", lambda e: e.widget is root and self.end_capture())
        root.withdraw()
        ui.setup(root)
        self.overlay = None if (MAC or LINUX) else Overlay(root, self.stop_recording)
        self.build()
        ui.dress(root)
        if MAC:
            root.createcommand("tk::mac::Quit", self.close)
            # opening the app again from Finder shows the settings
            root.createcommand("tk::mac::ReopenApplication", self.show_window)
        self.hotkeys = system.Hotkeys(self.clicks.put)
        combos = system.with_lossless(self.cfg["hotkeys"])
        taken = self.hotkeys.set(combos)
        if taken:
            self.status["text"] = tr("Shortcuts used by another program: {}").format(", ".join(
                combos[k] for k in taken))
        self.drops = queue.Queue()  # drops arrive outside the Tk loop, tick handles them
        self.corner = Corner(root, lambda *drop: self.drops.put(drop), self.cfg["monitor"])
        self.refresh_monitors()
        if CONFIG.exists():
            self.content.grid(row=0, column=0)
            ui.center(root)
        else:
            self.welcome()
        self.tick()
        if getattr(sys, "frozen", False):
            self.check_daily()

    def welcome(self):
        """The first run: where files go and where to find the program later."""
        page = ui.frame(self.root, padx=ui.px(28), pady=ui.px(24))
        page.grid(row=0, column=0)
        page.columnconfigure(0, weight=1)
        ui.label(page, tr("Where should Dumpy save your files?"), bold=True).grid(columnspan=2, sticky="w")
        ui.label(page, tr("Screenshots and recordings will go to this folder. You can change it later in the General tab."),
                 ui.MUTED, wraplength=ui.px(400)).grid(columnspan=2, sticky="w", pady=(ui.px(6), ui.px(18)))
        folder = ui.label(page, self.cfg["folder"], wraplength=ui.px(290))
        folder.grid(row=2, column=0, sticky="w")

        def change():
            self.pick_folder()
            folder["text"] = self.cfg["folder"]

        def accept():
            self.save_config()
            page.destroy()
            self.content.grid(row=0, column=0)
            ui.center(self.root)

        ui.Button(page, tr("Change…"), change).grid(row=2, column=1, sticky="e", padx=(ui.px(16), 0))
        ui.label(page, tr("When you close the window, Dumpy keeps running as an icon in the menu bar at the top of the screen.")
                 if MAC else tr("When you close the window, Dumpy keeps running as an icon next to the clock."),
                 ui.MUTED, wraplength=ui.px(400)).grid(columnspan=2, sticky="w", pady=ui.px(18))
        ready = ui.Button(page, tr("Use this folder"), accept, primary=True)
        ready.grid(columnspan=2, sticky="e")
        ui.center(self.root)
        self.root.deiconify()
        ready.focus_set()

    def build(self):
        """Window content and icon menu in the current language; the caller puts the content in the window."""
        self.content = page = ui.frame(self.root, padx=ui.px(16), pady=ui.px(16))
        capture = ui.frame(page)
        capture.grid(sticky="ew")
        self.tiles = [ui.Tile(capture, "", command, icon=icon, width=168) for icon, command in (
            ("full", self.capture_full), ("region", self.capture_region),
            ("record_sound", lambda: self.toggle_recording(sound_only=True)))]
        for i, tile in enumerate(self.tiles):
            capture.columnconfigure(i, weight=1)
            tile.grid(row=0, column=i, padx=(0 if i == 0 else ui.px(8), 0), sticky="ew")

        bar = ui.tab_bar(page)
        bar.grid(sticky="ew", pady=ui.px(14))
        stack = ui.frame(page)
        stack.grid(sticky="nsew")
        self.tab = tk.StringVar(value=self.tab.get() if hasattr(self, "tab") else "Screenshots")
        self.tabs = {}
        for i, (name, fill) in enumerate((("Screenshots", self.screenshots_tab), ("Recordings", self.recordings_tab),
                                          ("Shortcuts", self.hotkeys_tab), ("General", self.general_tab))):
            bar.columnconfigure(i, weight=1, uniform="tab")
            ui.Tab(bar, tr(name), self.tab, name, self.show_tab).grid(row=0, column=i, sticky="ew")
            self.tabs[name] = ui.frame(stack)
            self.tabs[name].grid(row=0, column=0, sticky="nsew")
            self.tabs[name].columnconfigure(0, weight=1)
            fill(self.tabs[name])
        stack.update_idletasks()  # all tabs are in one cell; its size stays, so the window does not jump
        stack.columnconfigure(0, weight=1, minsize=stack.winfo_reqwidth())
        stack.rowconfigure(0, minsize=stack.winfo_reqheight())
        self.show_tab()
        footer = ui.frame(page)
        footer.grid(sticky="ew", pady=(ui.px(14), 0))
        footer.columnconfigure(0, weight=1)
        self.status = ui.label(footer, tr("You can also drag files into the bottom-left corner of the screen."), ui.MUTED,
                               wraplength=ui.px(350), anchor="w")
        self.status.grid(row=0, column=0, sticky="ew")
        ui.Button(footer, tr("Compress files…"), self.open_batch, icon="compress").grid(
            row=0, column=1, sticky="e", padx=(ui.px(12), 0))
        self.menubar = MenuBar(self.clicks.put, [
            *((key, tr(title)) for key, title in self.HOTKEY_ACTIONS.items()), None,
            ("batch", tr("Compress files…")), ("settings", tr("Settings…")), ("update", self.update_button.text), None,
            ("quit", tr("Quit Dumpy"))])
        self.menubar.set_hotkeys(self.cfg["hotkeys"])

    def set_language(self, language):
        if language == lang.current:
            return
        lang.current = language
        self.set_config("language", language)
        self.menubar.close()
        old = self.content
        self.build()
        self.refresh_monitors()
        self.content.grid(row=0, column=0)  # over the old content, so a half-built window is never visible
        old.destroy()

    def refresh_monitors(self):
        """The choice of a monitor, shown only when there is more than one."""
        found = self.monitor_items()
        if len(found) < 2:
            self.monitor_row.grid_remove()
            return
        names = [name for name, *_ in self.corner.panel.monitors()]
        self.monitor.text = found[names.index(self.corner.monitor) if self.corner.monitor in names else 0][0]
        self.monitor_row.grid()

    def monitor_items(self):
        return [(f"{name}, {width}×{height}" + (f" ({tr('main')})" if i == 0 else ""), lambda n=name: self.set_monitor(n))
                for i, (name, _, _, width, height) in enumerate(self.corner.panel.monitors())]

    def set_monitor(self, name):
        self.corner.monitor = name
        self.set_config("monitor", name)
        self.refresh_monitors()
        self.corner.message(tr("Drop files in this corner."))  # shows which monitor it is

    def toggle_sound(self, key):
        self.set_config(key, self.sound[key].get())
        if key == "microphone" and self.cfg[key]:
            audio.ask_for_microphone(lambda: self.clicks.put("microphone_denied"))

    def microphone_denied(self):
        self.sound["microphone"].set(False)
        self.set_config("microphone", False)
        self.error(tr("Dumpy has no permission to use the microphone. Turn it on in System Settings → "
                      "Privacy & Security → Microphone."))

    def show_tab(self):
        self.end_capture()
        for name, tab in self.tabs.items():
            tab.grid() if name == self.tab.get() else tab.grid_remove()
        if self.tab.get() in ("Screenshots", "Recordings"):  # the other tabs do not change what the tiles do
            self.recordings = self.tab.get() == "Recordings"
        self.refresh_tiles()

    def refresh_tiles(self):
        full, region, sound = self.tiles
        full.icon = "stop" if self.rec else "record" if self.recordings else "full"
        full.text = (tr("Stop recording") if self.rec else tr("Record screen") if self.recordings
                     else tr("Full-screen screenshot"))
        region.text = tr("Record area") if self.recordings else tr("Area screenshot")
        sound.text = tr("Record sound")
        for control in (region, sound, *self.language_tabs):
            control.state(["disabled" if self.rec else "!disabled"])

    def capture_full(self):
        if self.rec or self.recordings:
            self.toggle_recording()
        else:
            self.shoot(self.grab_full)

    def capture_region(self):
        if self.recordings:
            self.record_region()
        else:
            self.shoot(self.grab_region)

    def format_list(self, f, key, options, columns, groups=None):
        """Format picker; the columns come from the name: "name: size, loss, time"."""
        places = 36, 194, 332, 416
        choice = tk.StringVar(value=self.cfg[key])
        header = ui.frame(f, height=ui.px(24))
        header.grid(sticky="ew")
        for x, text in zip(places, (tr("Format"), *columns)):
            ui.label(header, text, ui.MUTED).place(x=ui.px(x), y=0)
        sections = groups or [(None, list(options))]
        for i, (title, group) in enumerate(sections):
            if not group:
                continue
            if title:
                ui.label(f, title, ui.MUTED, bold=True).grid(
                    sticky="w", padx=(ui.px(12), 0), pady=(ui.px(8 if i else 2), ui.px(2)))
            for option in group:
                name, rest = option.split(": ")
                texts = [name, *({"lossless": "none"}.get(part, part.removeprefix("loss ").removeprefix("time "))
                                 for part in rest.split(", "))]
                ui.Choice(f, list(zip(places, map(tr_option, texts))), choice, option,
                          lambda: self.set_config(key, choice.get())).grid(sticky="ew")

    def screenshots_tab(self, f):
        groups = [
            (tr("WebP (lossless)"), [o for o in IMAGE if o.startswith("WebP")]),
            (tr("AVIF (smallest files)"), [o for o in IMAGE if o.startswith("AVIF")]),
        ]
        self.format_list(f, "image", IMAGE, (tr("vs. PNG"), tr("quality loss")), groups)

    def recordings_tab(self, f):
        groups = [
            ("H.264", [o for o in VIDEO if o.startswith("H.264")]),
            ("H.265 (HEVC)", [o for o in VIDEO if o.startswith("H.265")]),
            ("AV1 / VP9", [o for o in VIDEO if not o.startswith(("H.264", "H.265"))]),
        ]
        self.format_list(f, "video", VIDEO, (tr("vs. raw"), tr("quality loss"), tr("encoding time")), groups)
        sound = ui.frame(f)
        sound.grid(sticky="w", pady=(ui.px(12), 0), padx=(ui.px(11), 0))
        ui.label(sound, tr("Sound")).grid(row=0, column=0, padx=(0, ui.px(16)))
        self.sound = {}
        for i, (key, text) in enumerate((("system_audio", tr("computer")), ("microphone", tr("microphone"))), 1):
            self.sound[key] = tk.BooleanVar(value=self.cfg[key])
            switch = ui.Switch(sound, text, self.sound[key], lambda k=key: self.toggle_sound(k))
            switch.grid(row=0, column=i, padx=(0, ui.px(20)))
            if key == "system_audio" and not audio.SYSTEM_AUDIO:
                switch.state(["disabled"])

    def general_tab(self, f):
        def row(text, control, *place):
            """Adds a line with a title and a control on the right."""
            line = ui.frame(f)
            line.grid(sticky="ew", pady=ui.px(5))
            line.columnconfigure(1, weight=1)
            ui.label(line, text).grid(row=0, column=0, sticky="w")
            widget = control(line)
            widget.grid(row=0, column=2, sticky="e")
            return line, widget

        line, _ = row(tr("Save to"), lambda line: ui.Button(line, tr("Change…"), self.pick_folder))
        self.folder = ui.label(line, self.cfg["folder"], ui.MUTED, wraplength=ui.px(300))
        self.folder.grid(row=0, column=1, sticky="w", padx=ui.px(12))
        self.autostart = tk.BooleanVar(value=system.autostart_enabled())
        _, switch = row(tr("Start at login"), lambda line: ui.Switch(line, "", self.autostart, self.toggle_autostart))
        if not getattr(sys, "frozen", False):  # when run from source there is nothing to put into autostart
            switch.state(["disabled"])
        language = tk.StringVar(value=lang.current)
        self.language_tabs = []  # disabled while recording, because rebuilding would lose its state in the menu

        def languages(line):
            bar = ui.tab_bar(line)
            for i, (code, name) in enumerate(lang.LANGUAGES.items()):
                tab = ui.Tab(bar, name, language, code, lambda: self.root.after_idle(self.set_language, language.get()))
                tab.grid(row=0, column=i)
                self.language_tabs.append(tab)
            return bar

        row(tr("Language"), languages)
        self.monitor_row, self.monitor = row(tr("Drop corner on"), lambda line: ui.Menu(line, self.monitor_items, 290))
        update_title = tr("Update to {}").format(self.release["version"]) if self.release \
            else tr("Check for updates")
        _, self.update_button = row(f"Dumpy {update.VERSION}", lambda line: ui.Button(
            line, update_title, self.update_clicked, primary=bool(self.release)))
        if not getattr(sys, "frozen", False):  # when run from source, git does the updating
            self.update_button.state(["disabled"])

    HOTKEY_ACTIONS = {"full": "Full-screen screenshot", "region": "Area screenshot", "record": "Record screen",
                      "record_region": "Record area", "record_sound": "Record sound only"}

    def hotkeys_tab(self, f):
        self.capturing = None
        self.hotkey_buttons = {}
        for row, (key, title) in enumerate(self.HOTKEY_ACTIONS.items()):
            ui.label(f, tr(title)).grid(row=row, column=0, sticky="w", padx=(0, ui.px(24)), pady=ui.px(2))
            b = ui.Button(f, self.cfg["hotkeys"][key], lambda k=key: self.start_capture(k), width=180)
            b.grid(row=row, column=1, pady=ui.px(2), sticky="e")
            self.hotkey_buttons[key] = b
        ui.label(f, tr("Click a shortcut, then press a new one. Esc cancels.\n"
                       "Add {} to a shortcut to save without loss, whatever format you chose.").format(system.ALT),
                 ui.MUTED).grid(
            row=len(self.HOTKEY_ACTIONS), column=0, columnspan=2, sticky="w", pady=(ui.px(12), 0))

    def start_capture(self, key):
        self.end_capture()
        self.hotkeys.set({})  # otherwise the current shortcuts would fire instead of being read
        self.capturing = key
        self.hotkey_buttons[key].text = tr("Press a new shortcut…")
        self.root.focus_force()

    def capture_key(self, event):
        if not self.capturing:
            return None
        combo = system.combo_from_event(event)
        if event.keysym == "Escape":
            self.end_capture()
        elif combo and not system.valid_combo(combo):
            self.status["text"] = tr("{}: add {}").format(
                combo, tr("Cmd, Ctrl or Option") if MAC else tr("Ctrl or Alt"))
        elif combo:
            self.end_capture(combo)
        return "break"

    def end_capture(self, combo=None):
        key, self.capturing = self.capturing, None
        if not key:
            return
        old = self.cfg["hotkeys"]
        new = old | {key: combo} if combo else old
        if len(set(new.values())) < len(new):
            self.status["text"] = tr("{} is already used in Dumpy").format(combo)
            new = old
        failed = self.hotkeys.set(system.with_lossless(new))
        if key in failed and combo:
            self.status["text"] = tr("{} is used by another program").format(combo)
            new = old
            self.hotkeys.set(system.with_lossless(old))
        if new != old:
            self.set_config("hotkeys", new)
            self.status["text"] = f"{tr(self.HOTKEY_ACTIONS[key])}: {combo}"
            if key != "record_sound" and (key + "_lossless" in failed or key + "_lossless" not in system.with_lossless(new)):
                self.status["text"] += tr(", {} for saving without loss will not work with it").format(system.ALT)
        self.hotkey_buttons[key].text = new[key]
        self.menubar.set_hotkeys(new)

    def show_window(self):
        self.refresh_monitors()
        self.root.deiconify()
        self.root.lift()
        if MAC:
            activate()
        else:
            self.root.focus_force()

    def hide_window(self):
        self.end_capture()
        self.root.withdraw()

    def error(self, text):
        if MAC:
            activate()
        messagebox.showerror("Dumpy", text)

    def toggle_autostart(self):
        try:
            system.set_autostart(self.autostart.get())
        except OSError as e:
            self.error(tr("Could not change the login setting: {}").format(e))
        self.autostart.set(system.autostart_enabled())

    def set_config(self, key, value):
        self.cfg[key] = value
        self.save_config()

    def save_config(self):
        CONFIG.write_text(json.dumps(self.cfg, ensure_ascii=False), "utf-8")

    def pick_folder(self):
        folder = filedialog.askdirectory(initialdir=self.cfg["folder"])
        if folder:
            self.set_config("folder", folder)
            self.folder["text"] = folder

    # --- updates ---
    def check_daily(self):
        self.check_update(False)
        self.root.after(24 * 3600 * 1000, self.check_daily)

    def check_update(self, manual):
        self.run_update(update.available, lambda release: self.update_found(release, manual),
                        self.error if manual else lambda _: None)  # no need to bother the user when offline at startup

    def run_update(self, fn, on_result, on_error):
        if self.updating:
            return
        self.updating = True

        def work():
            try:
                result = fn()
            except Exception as e:
                self.update_results.put((on_error, str(e)))
            else:
                self.update_results.put((on_result, result))

        threading.Thread(target=work, daemon=True).start()

    def update_found(self, release, manual):
        self.release = release
        if release:
            title = tr("Update to {}").format(release["version"])
            self.update_button.primary = bool(self.release)
            self.update_button.text = title
            self.menubar.set_title("update", title)
            self.announce(tr("New version of Dumpy: {}").format(release["version"]))
        elif manual:
            self.announce(tr("You have the latest version ({})").format(update.VERSION))

    def announce(self, text):
        self.status["text"] = text
        if not self.rec and not self.shooting:  # keeps out of the picture
            self.corner.message(text)

    def update_clicked(self):
        if not getattr(sys, "frozen", False) or self.updating:
            return
        if not self.release:
            self.check_update(True)
            return
        app = update.target()
        self.announce(tr("Downloading Dumpy {}…").format(self.release["version"]))
        self.run_update(lambda: update.download(self.release, app), lambda work: self.install_update(work, app),
                        self.error)

    def open_batch(self):
        if self.batch_window and self.batch_window.window.winfo_exists():
            self.batch_window.window.deiconify()
            self.batch_window.window.lift()
            if MAC:
                activate()
            else:
                self.batch_window.window.focus_force()
            return
        self.batch_window = batch.BatchWindow(
            self.root, IMAGE, VIDEO, VIDEO_FILES, self.cfg["image"], self.cfg["video"], self.cfg["folder"],
            compress_file_result, custom_presets=self.cfg["custom_presets"],
            on_presets_changed=lambda p: self.set_config("custom_presets", p),
            on_close=lambda: setattr(self, "batch_window", None))
        self.batch_window.show()
        if MAC:
            activate()

    def trim(self, src):
        try:
            length = video_length(src)
        except RuntimeError as e:
            self.error(str(e))
            return
        trim.Trimmer(self.root, src, length, [*NICE, FFMPEG], NO_WINDOW | LOW_PRIORITY,
                     lambda start, end: self.submit(trim_video, src, self.cfg["folder"], start, end)).show()
        if MAC:
            activate()

    def install_update(self, work, app):
        self.updating = True  # a second click will not download it again
        if self.rec or self.shooting:  # closing would interrupt the user's work
            self.root.after(1000, self.install_update, work, app)
            return
        update.install(work, app)
        self.close()

    def submit(self, fn, *args):
        self.pending += 1
        self.status["text"] = tr("Saving…")
        self.pool.submit(fn, *args).add_done_callback(self.results.put)

    def tick(self):
        while not self.results.empty():
            done = self.results.get()
            self.pending -= 1
            if done.exception():
                self.error(str(done.exception()))
                self.status["text"] = tr("Saving failed")
            else:
                result = done.result()
                if isinstance(result, str):  # a file dropped in the corner
                    self.status["text"] = result
                else:
                    self.status["text"] = f"{result.name}: {result.stat().st_size / 1e6:.2f} MB" + (
                        tr(", without the graphics card") if result in WITHOUT_GPU else "")
                if not self.rec:  # keeps out of the recording
                    self.corner.message(self.status["text"])
            if self.pending:
                self.status["text"] += tr("  (saving more…)")
        if self.rec:
            proc, _, _, tracks = self.rec
            # ffmpeg died on its own, or no source works and there is nothing else to record
            if proc.poll() is not None if proc else all(t.error and not t.recorded for t in tracks):
                self.stop_recording()
        if not self.update_results.empty():
            self.updating = False
            handle, value = self.update_results.get()
            self.root.after_idle(handle, value)
        while not self.drops.empty():
            paths, action = self.drops.get()
            if action == "trim":
                self.corner.hide()
                for path in paths:
                    self.trim(Path(path))
                continue
            for path in paths:
                if action == "extract":
                    self.submit(extract_sound, Path(path), self.cfg["folder"])
                elif action == "clean":
                    self.submit(remove_metadata, Path(path), self.cfg["folder"])
                else:
                    self.submit(compress_file, Path(path), self.cfg["folder"], self.cfg["image"], self.cfg["video"])
            self.corner.message(
                {"extract": tr("Extracting sound, files: {}"), "clean": tr("Removing metadata, files: {}"),
                 "compress": tr("Compressing, files: {}")}[action].format(len(paths)))
        if not self.shooting:  # selecting an area is not dragging a file into the corner
            self.corner.tick()
        self.root.after(100, self.tick)
        if not self.clicks.empty():  # last, because "Quit" destroys the window
            self.actions[self.clicks.get()]()

    # --- screenshots ---
    def shoot(self, grab, force_lossless=False):
        if self.rec or self.shooting:  # the hotkey also works during another screenshot
            return
        self.shooting = True
        visible = self.root.state() == "normal"
        self.hide_window()
        self.corner.hide()
        self.root.after(300, self.shoot_hidden, grab, force_lossless, visible)  # time for the window to disappear

    def shoot_hidden(self, grab, force_lossless, visible):
        try:
            im = grab()
        except Exception as e:
            self.error(tr("Could not take the screenshot: {}").format(e))
            im = None
        finally:
            self.shooting = False
            if visible:
                self.root.deiconify()
        if im:
            fmt = lossless(IMAGE, self.cfg["image"]) if force_lossless else self.cfg["image"]
            self.submit(save_image, im, self.cfg["folder"], fmt)

    def grab_full(self):
        if LINUX:
            with tempfile.TemporaryDirectory() as d:
                png = Path(d) / "s.png"
                if shutil.which("spectacle"):
                    subprocess.run(["spectacle", "-b", "-n", "-f", "-o", str(png)], check=True)
                elif shutil.which("grim"):
                    subprocess.run(["grim", str(png)], check=True)
                else:
                    return ImageGrab.grab()
                with Image.open(png) as im:
                    im.load()
                    return im.copy()
        return ImageGrab.grab(all_screens=not MAC)

    def select_region(self, record=False):
        """What editor.edit returns; on Windows the area to record is moved to the coordinates of the whole desktop."""
        with tempfile.TemporaryDirectory() as d:
            if MAC:
                png = Path(d) / "s.png"
                x, y, *size = mouse_screen(main=record)  # recordings show only the main screen
                subprocess.run(["screencapture", "-x", "-R", f"{x},{y},{size[0]},{size[1]}", png])
                with Image.open(png) as im:
                    im.load()
                return editor.edit(self.root, im, (x, y), size, [(0, 0, *size)], png, record)
            if LINUX:
                im = self.grab_full()
                size = im.size
                mons = system.monitors()
                if len(mons) > 1:
                    dw = max(c for _, (_, _, c, _) in mons) or size[0]
                    dh = max(e for _, (_, _, _, e) in mons) or size[1]
                    kx, ky = size[0] / dw, size[1] / dh
                    screens = [(round(a * kx), round(b * ky), round(c * kx), round(e * ky))
                               for _, (a, b, c, e) in mons]
                else:
                    screens = [(0, 0, *size)]
                return editor.edit(self.root, im, (0, 0), size, screens, record=record)
            import ctypes
            x, y, *size = (ctypes.windll.user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
            screens = [(a - x, b - y, c - x, e - y) for _, (a, b, c, e) in system.monitors()]
            result = editor.edit(self.root, ImageGrab.grab(all_screens=True), (x, y), size, screens, record=record)
            return (x + result[0], y + result[1], *result[2:]) if record and result else result

    def grab_region(self):
        result = self.select_region()
        if not result:
            return None
        action, im = result
        if action == "copy":
            try:
                system.copy_image(im)
            except OSError as e:
                self.error(tr("Could not copy, saving to a file instead: {}").format(e))
                return im
            self.status["text"] = tr("Copied to clipboard")
            self.corner.message(self.status["text"])
            return None
        return im

    # --- recording ---
    def record_region(self, force_lossless=False):
        if self.rec:
            self.stop_recording()
            return
        if self.shooting:
            return
        self.shooting = True
        visible = self.root.state() == "normal"
        self.hide_window()
        self.corner.hide()
        self.root.after(300, self.record_region_hidden, force_lossless, visible)  # time for the window to disappear

    def record_region_hidden(self, force_lossless, visible):
        area = None
        try:
            area = self.select_region(record=True)
        except Exception as e:
            self.error(tr("Could not start recording: {}").format(e))
        finally:
            self.shooting = False
        if area:
            self.toggle_recording(force_lossless, area=area)
        elif visible:
            self.root.deiconify()

    def toggle_recording(self, force_lossless=False, sound_only=False, area=None):
        if self.rec:
            self.stop_recording()
            return
        if self.shooting:
            return
        if sound_only and not (self.cfg["system_audio"] and audio.SYSTEM_AUDIO or self.cfg["microphone"]):
            self.error(tr("Turn on computer sound or the microphone in the settings first."))
            return
        try:
            raw = new_path(self.cfg["folder"], ".raw.mkv")
            log = tempfile.TemporaryFile()
            tracks = audio.start(self.cfg["system_audio"], self.cfg["microphone"], raw)
            self.rec = (None if sound_only else start_recording(raw, log, area), raw, log, tracks)
        except OSError as e:
            self.error(tr("Could not start recording: {}").format(e))
            return
        SAVING.add(raw.name.removesuffix("raw.mkv"))
        self.rec_lossless = force_lossless
        self.refresh_tiles()
        self.status["text"] = tr("Recording…")
        self.hide_window()
        self.corner.hide()
        self.menubar.set_recording(True)
        if self.overlay:
            self.overlay.show()

    def stop_recording(self):
        rec, self.rec = self.rec, None
        self.refresh_tiles()
        if self.overlay:
            self.overlay.hide()
        self.menubar.set_recording(False)
        fmt = lossless(VIDEO, self.cfg["video"]) if self.rec_lossless else self.cfg["video"]
        self.submit(self.save_recording, rec, fmt)

    def save_recording(self, rec, fmt):
        try:
            return finish_recording(*rec, fmt)
        finally:
            SAVING.discard(rec[1].name.removesuffix("raw.mkv"))

    def close(self):
        if self.rec:
            self.stop_recording()
        if self.batch_window:
            self.batch_window.close()
        self.menubar.close()
        self.root.destroy()


def finish_recording(proc, raw, log, tracks, fmt):
    """proc is None for a recording of sound alone."""
    if proc:
        try:
            proc.communicate(b"q")  # "q" closes the file properly, kill could damage it
        except OSError:
            proc.wait()
    for track in tracks:
        track.close()
    with log:
        log.seek(0)
        error = log.read().decode(errors="replace")[-500:]
    if proc and (not raw.exists() or not raw.stat().st_size):
        for path in (raw, *(track.path for track in tracks)):
            path.unlink(missing_ok=True)
        raise RuntimeError(tr("Recording did not start (check the screen recording permission).") + "\n" + error)
    problems = ", ".join(dict.fromkeys(track.error for track in tracks if track.error))
    working = [track for track in tracks if track.recorded]
    if not proc and not working:
        for track in tracks:
            track.path.unlink(missing_ok=True)
        raise RuntimeError(tr("No sound was recorded.") + (f" ({problems})" if problems else ""))
    dst = convert_video(raw, fmt, working) if proc else convert_audio(raw, working)
    for track in tracks:
        track.path.unlink(missing_ok=True)
    if problems:
        text = tr("{}: {:.2f} MB, some sound is missing ({})") if working else tr("{}: {:.2f} MB, no sound ({})")
        return text.format(dst.name, dst.stat().st_size / 1e6, problems)
    return dst


if __name__ == "__main__":
    clicks = queue.Queue()
    if not MAC:
        if not system.single_instance(lambda: clicks.put("settings")):
            sys.exit()
        if not LINUX:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # otherwise the selection is misaligned on scaled displays
    root = tk.Tk()
    if not MAC and not LINUX and getattr(sys, "frozen", False):
        root.iconbitmap(default=sys.executable)  # logo from the .exe instead of the Tk feather
    App(root, clicks)
    root.mainloop()
