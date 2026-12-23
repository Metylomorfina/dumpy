"""Custom video compression presets (HandBrake-style codec, encoder, CRF/bitrate, container, audio, subtitles)."""
import re
import sys

CODECS = ("h265", "h264", "av1", "vp9")
ENCODERS = ("gpu", "cpu")
MODES = ("crf", "bitrate")
CONTAINERS = (".mp4", ".mkv")
AUDIO_MODES = ("aac", "opus", "copy", "none")

DEFAULT_PRESET = {
    "codec": "h265",
    "encoder": "gpu",
    "mode": "bitrate",
    "crf": 22,
    "bitrate": 10,
    "container": ".mp4",
    "audio": "aac",
    "subtitles": False,
}

MP4_AUDIO = {"aac", "mp3", "ac3", "eac3", "alac"}


def normalize(spec):
    """Validates and normalizes a custom preset dict, filling missing or invalid fields with defaults."""
    if not isinstance(spec, dict):
        return dict(DEFAULT_PRESET)
    out = dict(DEFAULT_PRESET)
    if spec.get("codec") in CODECS:
        out["codec"] = spec["codec"]
    if spec.get("encoder") in ENCODERS:
        out["encoder"] = spec["encoder"]
    if out["codec"] in ("av1", "vp9"):
        out["encoder"] = "cpu"
    if spec.get("mode") in MODES:
        out["mode"] = spec["mode"]
    try:
        out["crf"] = max(0, min(51, int(spec["crf"])))
    except (KeyError, TypeError, ValueError):
        pass
    try:
        out["bitrate"] = max(1, min(200, int(round(float(spec["bitrate"])))))
    except (KeyError, TypeError, ValueError):
        pass
    if spec.get("container") in CONTAINERS:
        out["container"] = spec["container"]
    if spec.get("audio") in AUDIO_MODES:
        out["audio"] = spec["audio"]
    out["subtitles"] = bool(spec.get("subtitles", False)) and out["container"] == ".mkv"
    return out


def describe(spec):
    """Short human-readable summary of a custom preset, e.g. 'H.265 GPU, 10 Mb/s, MKV'."""
    s = normalize(spec)
    codec = {"h265": "H.265", "h264": "H.264", "av1": "AV1", "vp9": "VP9"}[s["codec"]]
    enc = " GPU" if s["encoder"] == "gpu" else " CPU"
    quality = f"CRF {s['crf']}" if s["mode"] == "crf" else f"{s['bitrate']} Mb/s"
    ext = s["container"].lstrip(".").upper()
    return f"{codec}{enc}, {quality}, {ext}"


def estimate(spec):
    """Returns (saving, loss, time) estimates matching Dumpy's format table style."""
    s = normalize(spec)
    codec, enc, mode, crf, br = s["codec"], s["encoder"], s["mode"], s["crf"], s["bitrate"]
    if mode == "crf":
        loss = "none" if crf == 0 else "not visible" if crf <= 18 else "small" if crf <= 26 else "medium"
        if crf == 0:
            saving = "approx. −60%" if codec == "vp9" else "approx. −75%"
        elif crf <= 18:
            saving = "approx. −90%" if codec == "h264" else "approx. −93%"
        elif crf <= 24:
            saving = "approx. −95%" if codec == "h264" else "approx. −98%" if codec == "av1" else "approx. −97%"
        else:
            saving = "approx. −99%" if codec == "av1" else "approx. −98%"
    else:
        high, mid = (24, 12) if codec == "h264" else (18, 8)
        loss = "not visible" if br >= high else "small" if br >= mid else "medium"
        saving = "approx. −88%" if br >= 25 else "approx. −93%" if br >= 12 else "approx. −96%" if br >= 6 else "approx. −98%"
    time_est = "0.5–1×" if enc == "gpu" else {"h264": "1–2×", "h265": "2–4×", "vp9": "2–5×", "av1": "6–9×"}[codec]
    return saving, loss, time_est


def crf_to_bitrate(crf, codec):
    """Approximate Mb/s equivalent of CRF for encoders that only accept bitrate (Intel Mac VideoToolbox)."""
    base = 10.0 if codec == "h265" else 15.0
    return max(1, min(100, round(base * (2 ** ((22 - crf) / 4)))))


def build_attempts(spec, info, mac, linux=None):
    """Returns (ext, attempts) where each attempt is a full list of FFmpeg output arguments."""
    if linux is None:
        linux = not mac and sys.platform.startswith("linux")
    s = normalize(spec)
    codec, enc, mode = s["codec"], s["encoder"], s["mode"]
    crf, br = s["crf"], s["bitrate"]
    ext = s["container"]
    is_10bit = bool(re.search(r"yuv\w+1[02]le", info))

    common = ["-map", "0:V:0"]
    # audio mapping & codec
    audio_codecs = re.findall(r": Audio: (\w+)", info)
    if s["audio"] == "none":
        audio_args = ["-an"]
    elif s["audio"] == "aac":
        audio_args = ["-map", "0:a?", "-c:a", "aac", "-b:a", "256k"]
    elif s["audio"] == "opus":
        if ext == ".mp4":
            audio_args = ["-map", "0:a?", "-c:a", "aac", "-b:a", "256k"]
        else:
            audio_args = ["-map", "0:a?", "-c:a", "libopus", "-b:a", "192k"]
    else:  # copy
        if ext == ".mp4" and any(c not in MP4_AUDIO for c in audio_codecs):
            audio_args = ["-map", "0:a?", "-c:a", "aac", "-b:a", "256k"]
        else:
            audio_args = ["-map", "0:a?", "-c:a", "copy"]

    sub_args = ["-map", "0:s?", "-c:s", "copy"] if s["subtitles"] and ext == ".mkv" else []
    tail = [*audio_args, *sub_args, *(["-movflags", "+faststart"] if ext == ".mp4" else [])]
    vf = ["-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2"]

    video_variants = []
    vaapi_variants = []
    if codec == "h265":
        pix_cpu = "yuv420p10le" if is_10bit else "yuv420p"
        cpu_q = ["-crf", str(crf)] if mode == "crf" else ["-b:v", f"{br}M"]
        cpu_hevc = [*vf, "-c:v", "libx265", "-pix_fmt", pix_cpu, "-preset", "fast", *cpu_q,
                    "-tag:v", "hvc1", "-x265-params", "log-level=error"]
        if enc == "gpu":
            pix_gpu = ["-profile:v", "main10", "-pix_fmt", "p010le"] if is_10bit else ["-pix_fmt", "nv12"]
            if mac:
                vt_br = crf_to_bitrate(crf, "h265") if mode == "crf" else br
                if mode == "crf":
                    vt_q = max(1, min(100, round(100 - crf * 1.8)))
                    video_variants.append([*vf, "-c:v", "hevc_videotoolbox", *pix_gpu, "-q:v", str(vt_q), "-tag:v", "hvc1"])
                video_variants.append([*vf, "-c:v", "hevc_videotoolbox", *pix_gpu, "-b:v", f"{vt_br}M", "-tag:v", "hvc1"])
            elif linux:
                va_fmt = "p010le" if is_10bit else "nv12"
                va_q = ["-qp", str(crf)] if mode == "crf" else ["-b:v", f"{br}M"]
                va_prof = ["-profile:v", "main10"] if is_10bit else []
                vaapi_variants.append(["-vf", f"crop=trunc(iw/2)*2:trunc(ih/2)*2,format={va_fmt},hwupload",
                                       "-c:v", "hevc_vaapi", *va_prof, *va_q, "-tag:v", "hvc1"])
            else:
                if mode == "crf":
                    video_variants.append([*vf, "-c:v", "hevc_nvenc", *pix_gpu, "-preset", "p4", "-tune", "hq",
                                           "-rc", "vbr", "-cq", str(crf), "-b:v", "0", "-tag:v", "hvc1"])
                    video_variants.append([*vf, "-c:v", "hevc_qsv", *pix_gpu, "-global_quality", str(crf), "-tag:v", "hvc1"])
                    video_variants.append([*vf, "-c:v", "hevc_amf", *pix_gpu, "-rc", "cqp",
                                           "-qp_i", str(crf), "-qp_p", str(crf), "-tag:v", "hvc1"])
                else:
                    video_variants.append([*vf, "-c:v", "hevc_nvenc", *pix_gpu, "-preset", "p4", "-tune", "hq",
                                           "-b:v", f"{br}M", "-tag:v", "hvc1"])
                    video_variants.append([*vf, "-c:v", "hevc_qsv", *pix_gpu, "-b:v", f"{br}M", "-tag:v", "hvc1"])
                    video_variants.append([*vf, "-c:v", "hevc_amf", *pix_gpu, "-b:v", f"{br}M", "-tag:v", "hvc1"])
        video_variants.extend(vaapi_variants)
        video_variants.append(cpu_hevc)
    elif codec == "h264":
        cpu_q = ["-crf", str(crf)] if mode == "crf" else ["-b:v", f"{br}M"]
        cpu_h264 = [*vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", *cpu_q]
        if enc == "gpu":
            if mac:
                vt_br = crf_to_bitrate(crf, "h264") if mode == "crf" else br
                if mode == "crf":
                    vt_q = max(1, min(100, round(100 - crf * 1.8)))
                    video_variants.append([*vf, "-c:v", "h264_videotoolbox", "-pix_fmt", "nv12", "-q:v", str(vt_q)])
                video_variants.append([*vf, "-c:v", "h264_videotoolbox", "-pix_fmt", "nv12", "-b:v", f"{vt_br}M"])
            elif linux:
                va_q = ["-qp", str(crf)] if mode == "crf" else ["-b:v", f"{br}M"]
                vaapi_variants.append(["-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2,format=nv12,hwupload",
                                       "-c:v", "h264_vaapi", *va_q, "-profile:v", "high"])
            else:
                if mode == "crf":
                    video_variants.append([*vf, "-c:v", "h264_nvenc", "-pix_fmt", "nv12", "-preset", "p4", "-tune", "hq",
                                           "-rc", "vbr", "-cq", str(crf), "-b:v", "0", "-profile:v", "high"])
                    video_variants.append([*vf, "-c:v", "h264_qsv", "-pix_fmt", "nv12", "-global_quality", str(crf),
                                           "-profile:v", "high"])
                    video_variants.append([*vf, "-c:v", "h264_amf", "-pix_fmt", "nv12", "-rc", "cqp",
                                           "-qp_i", str(crf), "-qp_p", str(crf), "-profile:v", "high"])
                else:
                    video_variants.append([*vf, "-c:v", "h264_nvenc", "-pix_fmt", "nv12", "-preset", "p4", "-tune", "hq",
                                           "-b:v", f"{br}M", "-profile:v", "high"])
                    video_variants.append([*vf, "-c:v", "h264_qsv", "-pix_fmt", "nv12", "-b:v", f"{br}M", "-profile:v", "high"])
                    video_variants.append([*vf, "-c:v", "h264_amf", "-pix_fmt", "nv12", "-b:v", f"{br}M", "-profile:v", "high"])
        video_variants.extend(vaapi_variants)
        video_variants.append(cpu_h264)
    elif codec == "av1":
        pix = "yuv420p10le" if is_10bit else "yuv420p"
        q = ["-crf", str(crf), "-b:v", "0"] if mode == "crf" else ["-b:v", f"{br}M"]
        video_variants.append([*vf, "-c:v", "libaom-av1", "-pix_fmt", pix, *q, "-cpu-used", "6", "-row-mt", "1", "-tiles", "4x2"])
        video_variants.append([*vf, "-c:v", "libaom-av1", "-pix_fmt", pix, *q, "-cpu-used", "6", "-row-mt", "1"])
    elif codec == "vp9":
        pix = "yuv420p10le" if is_10bit else "yuv420p"
        q = ["-crf", str(crf), "-b:v", "0"] if mode == "crf" else ["-b:v", f"{br}M"]
        video_variants.append([*vf, "-c:v", "libvpx-vp9", "-pix_fmt", pix, *q, "-row-mt", "1", "-tile-columns", "2",
                               "-deadline", "good", "-cpu-used", "4"])

    return ext, [[*common, *v, *tail] for v in video_variants]
