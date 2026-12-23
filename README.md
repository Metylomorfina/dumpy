<p align="center"><img src="logo/dumpy.png" width="128" alt="Dumpy logo"></p>
<h1 align="center">Dumpy</h1>
<p align="center">
  Screenshots, screen recordings, and batch media compression — small from the start.<br>
  100% local, no account, for macOS, Windows, and Linux.
</p>
<p align="center">
  <a href="https://github.com/Metylomorfina/dumpy/releases/latest"><b>Download the latest version</b></a>
  ·
  <a href="#features">Features</a>
  ·
  <a href="#batch-compression--custom-presets">Batch compression</a>
  ·
  <a href="#formats">Formats</a>
  ·
  <a href="#installation">Installation</a>
</p>

![Dumpy main window with categorized formats and the batch compression window](docs/dumpy.png)

Most screenshot tools save bulky PNG files, and screen recorders produce video that is either huge or blurry. Dumpy saves
straight to modern space-saving formats — **lossless WebP** for screenshots and **lossless H.264** for recordings by default,
or **AVIF**, **AV1**, and **hardware-accelerated H.265 (HEVC) with 10-bit HDR support** when you want the smallest files fast.
It lives quietly in the menu bar (macOS) or system tray (Windows), requires no account, and never uploads your files.

The interface is available in **English** and **Polish**.

**Contents:** [Features](#features) · [Installation](#installation) · [Batch compression & custom presets](#batch-compression--custom-presets) ·
[Drop-to-compress corner](#drop-to-compress-corner) · [Area screenshots & editor](#area-screenshots--editor) · [Shortcuts](#shortcuts) ·
[Formats & 4K HDR](#formats--4k-hdr) · [How it works](#how-it-works) · [Updates](#updates) · [Privacy](#privacy) ·
[Limitations](#limitations) · [Development](#development)

---

## Features

### Captures & Editor
- **Full-screen and area screenshots**, saved directly as lossless WebP or high-efficiency AVIF — no PNG to convert later.
- **Built-in annotation editor:** pen, line, arrow, rectangle, highlighter, text (8 colors, undo), and a coarse mosaic tool to hide passwords, names, or faces. Save to disk or copy straight to the clipboard.
- **Screen and area recording** at 30 fps, recorded losslessly and compressed in the background after you stop.
- **System audio & microphone:** record computer sound, your microphone, or both mixed together without installing any virtual audio driver (ScreenCaptureKit on macOS, WASAPI loopback on Windows, PipeWire/PulseAudio on Linux).
- **Sound-only recording** saved as lossless FLAC.
- **Floating Stop window on Windows:** a compact always-on-top indicator with a blinking red dot and Stop button that stays invisible in the recording.

### Batch Compression & Media Tools
- **Batch compression window (*Compress files…*):** select multiple images/videos or entire folders (with optional recursive subfolders), pick a built-in preset or build and save your own custom video presets, and monitor progress in real time.
- **Custom video presets (HandBrake-style):** configure codec (`H.265`, `H.264`, `AV1`, `VP9`), encoder (`GPU` / `CPU`), quality (`CRF` or `Bitrate` in Mb/s), container (`MP4` / `MKV`), audio (`AAC 256k`, `Opus 192k`, `Copy original`, `No sound`), and keeping subtitles in MKV — with live size, quality loss, and encoding time estimates.
- **Hardware H.265 (HEVC) with 10-bit HDR10:** uses VideoToolbox (including Apple T2 / Apple Silicon engines on macOS), NVENC / QSV / AMF on Windows, and VA-API on Linux to compress 4K HDR videos quickly while keeping 10-bit HDR metadata intact.
- **Drop-to-compress corner:** drag files into the bottom-left corner of your chosen monitor to **compress**, **extract audio**, **trim videos**, or **strip metadata** (EXIF/GPS/camera info) without touching the originals.

### Everyday Polish
- **Categorized format lists:** formats are grouped cleanly into **WebP / AVIF** for images and **H.264 / H.265 (HEVC) / AV1 & VP9 / Saved presets** for videos, each showing expected size reduction, quality loss, and encoding time.
- **Global shortcuts** that work in any app, fully customizable — add `Alt` (`Option` on macOS) to any capture shortcut to force lossless output.
- **One-click updates** from GitHub Releases with SHA-256 verification (and code-signature verification on macOS).
- **Optional start at login.**

---

## Installation

Download the latest package from [Releases](https://github.com/Metylomorfina/dumpy/releases/latest). Dumpy has no paid Apple or Microsoft developer certificate, so your OS will show a first-run warning.

### macOS
*(Built on Intel macOS; runs on Apple Silicon via Rosetta)*

1. Unzip `Dumpy-macOS-Intel.zip` and move `Dumpy.app` to `Applications`.
2. Open it once, then go to **System Settings → Privacy & Security** and click **Open Anyway**.
3. On your first screenshot or recording, grant **Screen Recording** permission and restart Dumpy (without it, captures show only the wallpaper). Microphone permission is requested separately if you enable it.

### Windows 10/11 (64-bit)
*(Tested on Windows 11)*

1. Unzip the **entire** `Dumpy-Windows.zip` archive and run `Dumpy.exe`.
2. If SmartScreen appears, click **More info → Run anyway**.
3. Dumpy runs in the system tray next to the clock (check the `^` overflow arrow if hidden).

On first launch, Dumpy asks where to save files (default: `Pictures/Dumpy`). Click **Use this folder** or pick another location.

<details>
<summary><b>macOS still says there is no screen recording permission even though the toggle is on</b></summary>

This can happen after upgrading from v1.0 because macOS caches the old signature. Remove Dumpy from the Screen Recording list using the `−` button, or run this command in Terminal and grant permission again:

```bash
tccutil reset ScreenCapture local.dumpy
```

</details>

### Linux (CachyOS / Arch, KDE Plasma 6 Wayland)
*(Tested on CachyOS with KDE Plasma 6 on Wayland)*

1. Download `Dumpy-x86_64.AppImage` from Releases and make it executable:
   ```bash
   chmod +x Dumpy-x86_64.AppImage
   ./Dumpy-x86_64.AppImage
   ```
   *(If FUSE2 is not installed, run with `--appimage-extract-and-run`.)*
2. On first global shortcut registration or screen recording, approve the native KDE portal dialog (`GlobalShortcuts` / `ScreenCast`). Dumpy remembers your chosen screen via `restore_token`, so subsequent recordings start immediately.

**System requirements for Linux** (Arch / CachyOS):
- `ffmpeg` (for encoding and VA-API hardware acceleration)
- `spectacle` (or `grim`) for screenshots
- `wl-clipboard` (`wl-copy`) or `xclip` for copying images to the clipboard
- `pipewire-pulse` (`parec`, `pactl`) for computer sound and microphone recording
- `gstreamer` + `gst-plugin-pipewire` (`gst-launch-1.0`) for Wayland `ScreenCast` recording
- `xdg-desktop-portal` + `xdg-desktop-portal-kde` (for `GlobalShortcuts` and `ScreenCast`)
- `gtk-layer-shell` + `python-gobject` + `python-dbus` (for the native Wayland drop-to-compress corner and system tray icon)
- `tk` + `python-pillow` (when running from source)

On Arch / CachyOS, install the runtime packages with:
```bash
sudo pacman -S tk wl-clipboard gtk-layer-shell ffmpeg spectacle pipewire-pulse gst-plugin-pipewire python-gobject python-dbus python-pillow
```

---

## Batch compression & custom presets

Open **Compress files…** from the menu bar / tray icon or from the bottom-right button in Dumpy's main window.

<p align="center"><img src="docs/batch.png" width="620" alt="Batch compression window with custom video presets and live progress bar"></p>

- **Pick sources:** click **Add files…** or **Add folder…** (toggle **Include subfolders** to scan nested folders automatically). Hidden files and in-progress `.raw.mkv` recordings are ignored.
- **Live progress & immediate stop:** the progress bar and percentage update continuously inside every video encode by reading FFmpeg's live progress stream — even when compressing a single large 4K movie. Clicking **Stop** immediately cancels the active encode and removes any partial output file.
- **Non-destructive:** originals are never overwritten or deleted. If a compressed file would end up larger than the original (except HEIC photos, which are also converted for compatibility), Dumpy discards it and keeps the original.
- **Custom video presets:** click **Custom…** (or pick *Custom settings…* from the Videos dropdown) to configure:
  - **Codec:** `H.265`, `H.264`, `AV1`, or `VP9`
  - **Encoder:** `GPU` (hardware) or `CPU` (software)
  - **Quality:** **CRF** (0–51, constant quality) or **Bitrate** (1–200 Mb/s)
  - **Container:** `MP4` (web/phone friendly with `+faststart`) or `MKV`
  - **Sound:** `AAC 256k`, `Opus 192k (MKV)`, `Copy original`, or `No sound`
  - **Subtitles:** toggle **Keep subtitles** when using `MKV` to preserve embedded tracks (e.g. PGS/SRT from Blu-rays)
  - **Save & reuse:** give your configuration a name and click **Save preset** — it is saved to `~/.dumpy.json` and appears under **Saved presets** in the Videos dropdown along with live size, quality, and speed estimates.

---

## Drop-to-compress corner

Drag one or more files into the **bottom-left corner** of your screen to reveal the 4-zone action panel (on multi-monitor setups, choose which monitor hosts the corner in *General*):

<p align="center"><img src="docs/corner-demo.gif" width="680" alt="Dragging a file into Dumpy's bottom-left drop corner to compress it"></p>

| Zone | What it does |
|---|---|
| **Compress** | Converts images (including iPhone HEIC) and videos using the formats selected in Settings. Keeps originals and discards results that aren't smaller. |
| **Extract sound** | Copies the first audio stream out of a video without re-encoding (`M4A`, `MP3`, `Opus`, `FLAC`, or `MKA`; uncompressed PCM is packed into `FLAC`). |
| **Trim** | Opens a frame-accurate trimming window with start/end handles and keyboard nudging (`←`/`→` by 0.1 s, `Shift+←`/`→` by 1 s). Lossless recordings stay lossless; 10-bit HDR stays 10-bit HEVC. |
| **Remove metadata** | Strips GPS location, camera model, and dates from JPG, PNG, WebP, HEIC, AVIF, and videos without re-encoding a single pixel. Keeps orientation and color profiles. |

---

## Area screenshots & editor

<p align="center">
  <img src="docs/editor.png" width="440" alt="Area screenshot editor on macOS">
  <img src="docs/windows.png" width="370" alt="Area screenshot editor on Windows 11">
</p>

The screen freezes and dims. Drag to select a region, drag inside to move it, or drag any edge/corner to resize. Pick a drawing tool to annotate inside the selection (click the active tool again to return to moving/resizing).

| Key (`Cmd` instead of `Ctrl` on macOS) | Action |
|---|---|
| `Enter` or `Ctrl+S` | Save to file |
| `Ctrl+C` | Copy to clipboard without saving a file |
| `Ctrl+Z` | Undo last drawing |
| `Ctrl+A` | Select the entire screen |
| `Esc` | Finish typing / close color palette, then cancel without saving |

When recording an area (`Ctrl+Shift+6`), select the region the same way and press `Enter` (or click the Record button).

---

## Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+Shift+3` | Full-screen screenshot |
| `Ctrl+Shift+4` | Area screenshot |
| `Ctrl+Shift+5` | Start / stop recording the screen |
| `Ctrl+Shift+6` | Start / stop recording a selected area |
| `Ctrl+Shift+9` | Start / stop recording sound only |

**Add `Alt`** (**`Option`** on macOS) to any screenshot or video shortcut to force **lossless** output regardless of your selected format (for example `Ctrl+Alt+Shift+3`). Sound-only recording is always lossless FLAC.

Shortcuts are identical on macOS and Windows (`Ctrl`, not `Cmd`, on macOS) and can be customized in the **Shortcuts** tab:

<p align="center"><img src="docs/shortcuts.png" width="540" alt="Shortcuts tab in Dumpy"></p>

> **Note:** The `Alt` lossless modifier works with `F` keys and with `Shift` + digits. With letter keys, `Ctrl+Alt` types national characters (such as `ę`) on some Windows keyboard layouts, so Dumpy disables the `Alt` variant there and notifies you.

---

## Formats & 4K HDR

Estimates below were measured on a 4096×2560 screen (macOS, i7-9750H): screenshots vs. PNG, recordings vs. raw capture, encoding time as a multiple of video length.

### Images

| Category | Format | Size vs. PNG | Quality loss |
|---|---|---|---|
| **WebP (lossless)** | **WebP** *(default)* | approx. −45 to −65% | none |
| **AVIF (smallest files)** | AVIF 95 | approx. −80 to −90% | not visible |
| **AVIF (smallest files)** | AVIF 80 | approx. −90 to −99% | small |

### Videos

| Category | Format | Size vs. raw | Quality loss | Encoding time |
|---|---|---|---|---|
| **H.264** | **H.264 fast (MKV)** *(default)* | approx. −75% | none | 1–2× |
| **H.264** | H.264 strong (MKV) | approx. −80 to −85% | none | 2–4× |
| **H.264** | H.264 max (MKV) | approx. −90% | none | 4–7× |
| **H.264** | H.264 compatible (MP4) | approx. −97% | small | 1× |
| **H.264** | H.264 GPU (MP4) | approx. −92% | small | 0.5–1× |
| **H.265 (HEVC)** | **H.265 GPU (MP4)** | approx. −95% | small | 0.5–1× |
| **AV1 / VP9** | VP9 (WebM) | approx. −60% | none | 1–2× |
| **AV1 / VP9** | AV1 (MP4) | approx. −98% | small | 6–9× |

- **Audio in recordings:** lossless FLAC in MKV, Opus 192 kb/s in WebM, and AAC 256 kb/s in MP4.
- **Which format should I pick?**
  - Keep the **defaults** (`WebP` + `H.264 fast`) when you want every pixel preserved.
  - Pick **H.264 compatible** for clips you send to others (plays in every browser, phone, and chat app).
  - Pick **H.265 GPU** (or a custom H.265 MKV preset) for large 4K / HDR videos — e.g. a 33 GB 2-hour 4K HDR10 Blu-ray compresses down to ~9 GB (~−73%) in ~1.3 hours on an Intel Mac with T2 while keeping full 10-bit HDR10 metadata intact.
  - Pick **AVIF 95** or **AV1** when smallest possible file size matters more than encoding speed.
- **Why is there no lossless AVIF or AV1?** In our measurements they produced larger files than lossless WebP and lossless H.264.

---

## How it works

- **Screenshots:** captured straight into memory. Area screenshots display the frozen frame with vector shapes drawn on top and rendered onto the full-resolution image only when saving, keeping annotations sharp on Retina and scaled displays. If a format's dimension limit is exceeded (WebP maxes out at 16,383 px), Dumpy falls back to PNG rather than losing the capture.
- **Recordings:** recorded in two stages so strong compression never drops frames:
  1. FFmpeg captures a fast lossless `.raw.mkv` while recording.
  2. After you stop, Dumpy encodes it in the background at low CPU priority and deletes the raw file only after encoding succeeds.
- **Hardware encoding (GPU):** uses **VideoToolbox** on macOS (Intel Quick Sync / AMD / Apple T2 / Apple Silicon), **NVENC → QSV → AMF** on Windows, and **VA-API** (`h264_vaapi` / `hevc_vaapi`) on Linux. If hardware encoding fails (unsupported dimensions, old driver, missing GPU), Dumpy automatically falls back to CPU (`libx264` / `libx265`) and lets you know.
- **10-bit HDR:** when compressing 10-bit YUV sources with `H.265 GPU` or custom H.265/AV1/VP9 presets, Dumpy automatically switches to 10-bit profiles (`main10` / `p010le` / `yuv420p10le`) so HDR10 color primaries and mastering metadata stay intact.
- **Audio sync:** ScreenCaptureKit (macOS) and WASAPI loopback (Windows) attach system timestamps to every audio block and video frame so gaps are filled with silence and audio never drifts out of sync.

---

## Updates

Dumpy checks GitHub Releases on startup and once a day. When a new version is available, **Update to…** appears in the tray/menu bar and in *General*. Nothing installs without your click.

After clicking, Dumpy downloads the archive, verifies its **SHA-256** digest (and on macOS verifies that it is signed with the same key), waits for active work to finish, swaps the app in place, and restarts. If anything fails, the previous version is restored automatically.

---

## Privacy

- No account, no telemetry, no analytics, no cloud uploads.
- The only network traffic is checking for and downloading updates from GitHub Releases.
- Computer audio is recorded only while a screen/sound recording is active; the microphone is off by default.
- Settings and saved custom presets are stored locally in `~/.dumpy.json`.
- Compressed photos keep their original metadata by default — drop them on **Remove metadata** before sharing if you want location/camera info stripped.

---

## Limitations

- Recording computer sound on macOS requires **macOS 13** or newer.
- On macOS, screen and area recordings capture the **main display**; Windows captures across all monitors.
- The floating Stop window requires Windows 10 (2004+) and is not shown on macOS (where it would appear inside the recording).
- Raw recordings stay on disk until background encoding finishes (4K animation can use 5–6 GB/minute temporarily).
- Video trimming cuts only the start and end (no playback or middle-cut yet).
- 16-bit, CMYK, and multi-page TIFF images are skipped to prevent data loss; 10-bit HEIC photos are converted to 8-bit with a notice.

---

## Development

Dumpy is written in Python using Tk, Pillow, pillow-heif, and FFmpeg (via `imageio-ffmpeg`). Requires Python 3.11+ with Tk (on macOS, Tk 9 from the python.org 3.14 installer).

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip
.venv/bin/python app.py                       # Windows: .venv\Scripts\python
```

| File | Contents |
|---|---|
| `app.py` | Main app, settings window, format definitions, encoding, recording |
| `batch.py` | Batch compression window, custom preset UI, live progress |
| `presets.py` | Custom video preset schema, FFmpeg arg builder, size/quality/time estimates |
| `editor.py` | Area selection and annotation editor |
| `audio.py` | System audio and microphone capture |
| `corner.py` | Bottom-left drag-and-drop panel |
| `overlay.py` | Floating Stop window on Windows |
| `trim.py` | Frame-accurate video trimming window |
| `ui.py` | Dark cross-platform canvas widgets (`Button`, `Tile`, `Tab`, `Choice`, `Switch`, `Menu`, `Progress`) |
| `metadata.py` | Lossless image metadata stripping |
| `lang.py` | Polish translations (`PL`) |
| `system.py` | Global hotkeys, clipboard, start at login |
| `menubar.py`, `tray.py` | Menu bar (macOS) and system tray (Windows) |
| `update.py` | Version constant, GitHub update check, verification, and atomic swap |

### Tests

```bash
.venv/bin/python test_app.py
.venv/bin/python test_batch.py
.venv/bin/python test_corner.py
.venv/bin/python test_audio.py
.venv/bin/python test_editor.py
.venv/bin/python test_lang.py
.venv/bin/python test_trim.py
.venv/bin/python test_ui.py
.venv/bin/python test_update.py
```

### Building & releasing

- **macOS:** `./build_mac.sh` builds and signs `dist/Dumpy.app` and `dist/Dumpy-macOS-Intel.zip` using `~/.dumpy-signing` (back up this key — macOS updates require matching signatures).
- **Linux:** `./build_linux.sh` builds `dist/Dumpy-x86_64.AppImage`. `.github/workflows/build-linux.yml` automatically builds and attaches it to every published GitHub Release.
- **Windows:** `.github/workflows/build-windows.yml` automatically runs tests, builds `Dumpy-Windows.zip` on `windows-latest`, and attaches it to every published GitHub Release. Manual build:
  ```bash
  pyinstaller --windowed --name Dumpy --icon logo/dumpy.png --collect-all imageio_ffmpeg --collect-all pillow_heif --collect-all tkinterdnd2 app.py
  ```

---

## License

[GPL-3.0](LICENSE). Prebuilt packages bundle FFmpeg and third-party libraries listed in [THIRD_PARTY.md](THIRD_PARTY.md).
