<p align="center"><img src="logo/dumpy.png" width="128" alt="Dumpy logo"></p>
<h1 align="center">Dumpy</h1>
<p align="center">Screenshots and screen recordings that are small from the start.<br>For macOS and Windows.</p>
<p align="center"><a href="https://github.com/Metylomorfina/dumpy/releases/latest"><b>Download the latest version</b></a></p>

![Settings window and the drawing toolbar shown after taking a screenshot](docs/dumpy.png)

Most screenshot tools save PNG files, and many recorders save video that is either huge or blurry. Dumpy saves
straight to modern formats: **lossless WebP** for screenshots and **lossless H.264** for recordings by default, or AVIF
and AV1 when you want the smallest file. It lives in the menu bar (macOS) or next to the clock (Windows), needs no
account, and your captures never leave your computer.

The interface is available in English and Polish.

**Contents:** [Features](#features) · [Installation](#installation) · [Shortcuts](#shortcuts) ·
[Area screenshots](#area-screenshots) · [Formats](#formats) · [How it works](#how-it-works) ·
[Updates](#updates) · [Privacy](#privacy) · [Limitations](#limitations) · [Development](#development)

## Features

- **Full-screen and area screenshots**, saved directly as lossless WebP or as AVIF. No PNG to convert later.
- **Draw before you save:** pen, line, arrow, rectangle, highlighter and text, in eight colors, with undo.
  Hide passwords, names or faces under a coarse mosaic. Save the result to a file or copy it to the clipboard.
- **Recording of the screen or a selected area** at 30 fps, lossless by default, compressed in the background after you stop.
- **Sound in recordings:** what the computer plays, your microphone, or both mixed together. No virtual audio driver needed.
- **Stop button in sight:** on Windows a small window with a blinking red dot, "Recording…" and a stop button stays on top while you
  record. It does not appear in the recording, and you can drag it by the dot.
- **Sound-only recording** of the same sources, saved as lossless FLAC.
- **Drop-to-compress corner:** drag images or videos into the bottom-left corner of the screen and drop them there.
  With more than one monitor, you choose in the settings which one has the corner.
  Dumpy writes a smaller copy and keeps the original. HEIC photos from an iPhone work too.
- **Batch compression window:** open "Compress files…" from the icon's menu or the main window to pick multiple files or
  a folder (with optional subfolders), choose a ready-made preset or configure and save custom video presets (codec, GPU/CPU,
  CRF or bitrate, MP4/MKV, audio, subtitles, with live size/quality/time estimates), and watch the live progress bar.
- **Extract sound from a video:** drop it on the upper left part of the same panel.
- **Trim a video:** drop it on the upper right part, drag the two handles and save a copy without the beginning or the end.
- **Remove metadata:** drop a photo or a video on the lower right part to get a copy without location, camera and dates. The
  picture itself is not touched.
- **Know the cost before you choose:** every format shows its expected size, quality loss and encoding time.
- **Global shortcuts** that work in any program and can be changed. Add Alt (Option on a Mac) to capture without loss,
  whatever format you picked.
- **One-click updates** from the icon's menu or from the settings.
- **Start at login**, optional.

## Installation

Get the package from [Releases](https://github.com/Metylomorfina/dumpy/releases/latest). The app has no paid Apple or
Microsoft signature, so the system shows a warning the first time you open it.

**macOS** (built on an Intel Mac; on Apple Silicon it needs Rosetta and has not been tested there)

1. Unzip `Dumpy-macOS-Intel.zip` and move `Dumpy.app` to Applications.
2. Try to open it, then go to System Settings → Privacy & Security and click "Open Anyway".
3. When you take the first screenshot, allow screen recording and restart Dumpy. Without this permission screenshots
   show only the wallpaper. macOS asks about the microphone separately when you turn it on in the settings.

**Windows 10/11, 64-bit** (tested on Windows 11)

1. Unzip the **whole** `Dumpy-Windows.zip` and run `Dumpy.exe`.
2. If a warning appears, click "More info" → "Run anyway".
3. The icon may be hidden under the `^` arrow next to the clock.

On the first start Dumpy asks where to save files. Click "Use this folder" to keep `Pictures/Dumpy`.

<details>
<summary><b>macOS still says there is no permission, although the switch is on</b></summary>

This can happen after moving from version 1.0, because macOS remembers the old signature. Remove Dumpy from the list with
the "−" button, or run the command below in Terminal, then allow it again.

    tccutil reset ScreenCapture local.dumpy

</details>

## Shortcuts

| Shortcut | Action |
|---|---|
| Ctrl+Shift+3 | full-screen screenshot |
| Ctrl+Shift+4 | area screenshot |
| Ctrl+Shift+5 | start and stop recording the screen |
| Ctrl+Shift+6 | start and stop recording a selected area |
| Ctrl+Shift+9 | start and stop recording sound only |

**Add Alt** (Option on a Mac) to save without loss, whatever format you chose: for example Ctrl+Alt+Shift+3. Sound alone is
always lossless. If you change a shortcut, this works with F keys and with digits together with Shift, unless the shortcut
already has Alt. With other keys Ctrl+Alt types characters such as ę on some Windows keyboards.

The shortcuts are the same on both systems (Ctrl, not Cmd, on a Mac). To change one, open the settings from
the icon's menu, go to the "Shortcuts" tab, click the shortcut and press a new one.

<img src="docs/shortcuts.png" width="560" alt="Shortcuts tab">

The large buttons in the settings follow the tab: in "Screenshots" they take a screenshot, in "Recordings" they record
the screen or a selected area.

## Area screenshots

<img src="docs/editor.png" width="440" alt="Editor on macOS"> <img src="docs/windows.png" width="370" alt="Editor on Windows 11">

The screen freezes and dims. Drag to select an area, then adjust it: drag inside to move it, drag an edge or a corner
to resize it. Pick a tool to draw inside the selection, and click the same tool again to go back to moving.

| Key (Cmd instead of Ctrl on a Mac) | Action |
|---|---|
| Enter or Ctrl+S | save to a file |
| Ctrl+C | copy to the clipboard without saving a file |
| Ctrl+Z | undo the last drawing |
| Ctrl+A | select the whole screen |
| Esc | finish typing or close the color palette, then leave without saving |

To record an area, select it in the same way and press Enter or the record button. There are no drawing tools then.

## Formats

The numbers come from a few samples captured on a 4096×2560 screen. Your results will vary with the content.

| Screenshots | Size compared with PNG | Quality loss |
|---|---|---|
| **WebP** (default) | about −45 to −65% | none |
| AVIF 95 | about −80 to −90% | not visible |
| AVIF 80 | about −90 to −99% | small |

| Recordings | Size compared with the raw recording | Quality loss | Encoding time |
|---|---|---|---|
| **H.264 fast, MKV** (default) | about −75% | none | 1–2× the recording's length |
| H.264 strong, MKV | about −80 to −85% | none | 2–4× |
| H.264 max, MKV | about −90% | none | 4–7× |
| VP9, WebM | about −60% | none | 1–2× |
| AV1, MP4 | about −98% | small | 6–9× |
| H.264 compatible, MP4 | about −97% | small | 1× |
| H.264 GPU, MP4 | about −92% | small | 0.5–1× |
| H.265 GPU, MP4 | about −95% | small | 0.5–1× |

Sound is stored as lossless FLAC in MKV, Opus 192 kb/s in WebM and AAC 256 kb/s in MP4. WebM does not allow a lossless
audio format, so with VP9 only the picture is lossless.

**Which one should I pick?** Keep the defaults if you want every pixel intact. Choose AVIF 95 or AV1 if size matters
more. Choose H.264 compatible for recordings you send to others: it opens in practically any player, phone and browser.
H.264 GPU is just as compatible and takes work off the processor, but the files are 2–3 times larger, and on our test Mac
it was only about 20% faster.

**Why is there no lossless AVIF or AV1?** In our measurements they came out larger than lossless WebP and H.264.

## How it works

**Screenshots.** Dumpy reads the screen into memory. For an area screenshot it shows that frozen image with the editor
on top; your drawings are kept as shapes and painted onto the full-resolution image only when you save, so they stay
sharp on Retina and scaled displays. The image is then encoded in the background. If a format can't hold it (WebP is
limited to 16383 pixels per side), Dumpy saves a PNG instead of losing the screenshot.

**Recordings.** Strong compression is too slow to run live, so it happens in two steps:

1. While recording, FFmpeg writes a lossless file with the fastest settings, so that it can keep up with the screen.
2. After you stop, Dumpy converts that file to your chosen format in the background, at low priority. The raw file is
   deleted only after the conversion succeeds.

**Graphics card.** The H.264 GPU format uses the encoder built into the Mac, or a card from NVIDIA, Intel or AMD on Windows.
If the card cannot do it, for example because of an old driver or a picture wider than it accepts (4096 pixels for H.264 on
NVIDIA, so two monitors side by side are usually too wide), the processor encodes the file instead, and the message says
"without the graphics card". Only encoding moves to the card; reading the raw file and converting colors does not.

Colors are stored as RGB in the lossless formats, so small colored text does not get the blur typical of ordinary video.

**Sound.** Computer sound comes from ScreenCaptureKit on macOS and WASAPI loopback on Windows, so nothing has to be
installed. Every piece of sound and every video frame carries a timestamp from the system, and Dumpy lines them up when it
converts the recording. Gaps are filled with silence, so sound and picture do not drift apart. If a source fails, for example
because there is no microphone, the video is still saved and a message says what is missing.

**Sound-only recordings** use the sources switched on in the settings and mix them into one FLAC file. Until you stop,
the raw sound takes about 1.4 GB per hour for each source.

**Extracting sound.** Dumpy copies the first sound track out of the video without encoding it again, so nothing is lost and
it takes a moment. The file type depends on what is inside: usually M4A, MP3, Opus or FLAC, and MKA for rarer formats.
Uncompressed sound is packed into FLAC.

**The corner panel.** It appears when you drag a file into the bottom-left corner of the main screen, or of another
monitor chosen in the settings. If that monitor is disconnected, the corner moves back to the main one.

<img src="docs/corner.png" width="400" alt="Panel with four zones: extract sound, trim, compress, remove metadata">

**Trimming.** A window shows the frame at the handle you are moving: the first one that stays or the last one. Save writes a
new file and leaves the original alone. Simply copying a part of a video can only start at certain frames, often many seconds
apart, so Dumpy encodes the chosen part again and the cut is exact. Lossless recordings stay lossless. Other videos are
saved as high-quality MP4 (H.264, or H.265 for 10-bit video), with a small loss that should not be visible.

**Removing metadata.** Works with JPG, PNG, WebP, HEIC, AVIF and videos. Dumpy cuts out or blanks only the metadata and never
encodes again, so every pixel stays the same. It keeps what is needed to show the file correctly: the rotation and the
color profile. It also drops extra images that phones attach to a JPG, such as previews and HDR gain maps, because they
carry their own metadata.

**Drop-to-compress corner.** Files dropped in the corner, on the lower left part of the panel, are converted to the formats
chosen in the settings.

- The original always stays, and existing files are never overwritten.
- If the result would be larger, it is thrown away. HEIC is the exception, because people often convert it just to be
  able to open it.
- Photo metadata and color profiles are carried over, and so is a video's sound. It is copied as is, or encoded to Opus
  for WebM and to AAC for MP4 (unless it is AAC already).
- Ordinary JPG and MP4 files are already compressed with loss, so lossless formats rarely make them smaller. Choose AVIF,
  AV1 or H.264 compatible for those.

## Updates

Dumpy looks for a new release when it starts and once a day. If there is one, you see a short message, and
"Update to…" appears in the icon's menu and in the settings. Nothing is installed until you click it.
You can also check yourself with "Check for updates".

After the click, Dumpy downloads the package from GitHub, checks its SHA-256 sum (and on macOS that it was signed with the
same key), finishes any running work, swaps the files and starts again. If the swap fails, the old version comes back.

On Windows the first start after an update can take a minute or two while Defender scans the new files.

Version 1.0 has no updater, so a newer version has to be downloaded by hand.

## Privacy

- There is no account, no telemetry and no upload. Everything is processed on your computer.
- The only network traffic is the update check and download, both from GitHub.
- Computer sound is recorded by default, only while you are recording the screen or sound. The microphone is off until you
  turn it on. Both switches are in the settings.
- Files go to `Pictures/Dumpy` (you can change the folder), settings to `.dumpy.json` in your home folder.
- Compressed photos **keep their metadata, including location**. Drop them on "Remove metadata" before
  sharing them.

## Limitations

- Recording computer sound needs macOS 13 or newer. Dumpy uses the default speakers and microphone of the system.
- macOS records only the main screen, also when you select an area; Windows records all screens together.
- The window with the stop button needs Windows 10 version 2004 or newer. macOS has none, because it would show up in the
  recording; stop from the icon in the menu bar or with the shortcut.
- An area is selected on the screen with the mouse on macOS, and across all screens on Windows.
- The raw recording stays on disk until the conversion ends. Full-screen 4K animation can take 5–6 GB per minute.
- Trimming cuts off only the beginning and the end. The window has no playback, and a part from the middle cannot be removed.
- A recording can be dropped in the corner only after it is saved; until then Dumpy asks you to try again in a moment.
- Lossless MKV files need a player such as VLC or mpv. QuickTime will most likely not open them. Choose H.264
  compatible if that matters more than a perfect picture.
- 16-bit, CMYK and multi-page images are skipped, because converting them would lose data. 10-bit HEIC photos are reduced
  to 8 bits, and Dumpy tells you when that happens.

## Development

Dumpy is written in Python with Tk, Pillow and FFmpeg. You need Python 3.11+ with Tk; on macOS use Tk 9, which comes with
the Python 3.14 installer from python.org.

    python -m venv .venv
    .venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip
    .venv/bin/python app.py                       # Windows: .venv\Scripts\python

| File | Contents |
|---|---|
| `app.py` | main program, settings window, formats, encoding, recording |
| `batch.py` | window for batch-compressing files and folders |
| `presets.py` | custom video presets, estimates and FFmpeg arguments |
| `editor.py` | area selection and drawing |
| `audio.py` | computer sound and microphone |
| `corner.py` | panel in the corner of the screen |
| `overlay.py` | window with the stop button on Windows |
| `trim.py` | window for trimming videos |
| `ui.py` | colors, icons and controls shared by all windows |
| `metadata.py` | removing metadata from images |
| `lang.py` | Polish translation of the interface |
| `system.py` | shortcuts, clipboard, start at login |
| `menubar.py`, `tray.py` | icon and menu on macOS and Windows |
| `update.py` | version number, update check and installation |

Tests:

    .venv/bin/python test_app.py
    .venv/bin/python test_batch.py
    .venv/bin/python test_corner.py
    .venv/bin/python test_audio.py
    .venv/bin/python test_editor.py
    .venv/bin/python test_lang.py
    .venv/bin/python test_trim.py
    .venv/bin/python test_ui.py
    .venv/bin/python test_update.py

Building, separately on each system (needs `pip install pyinstaller`):

    ./build_mac.sh     # macOS
    pyinstaller --windowed --name Dumpy --icon logo/dumpy.png --collect-all imageio_ffmpeg --collect-all pillow_heif --collect-all tkinterdnd2 app.py     # Windows

To publish a release, change `VERSION` in `update.py`, build both packages and attach them to a release tagged
`v<VERSION>` as `Dumpy-macOS-Intel.zip` and `Dumpy-Windows.zip`. The updater looks for exactly these names.

On first use `build_mac.sh` creates a signing key in `~/.dumpy-signing`. Back it up: Dumpy on macOS accepts only updates
signed with the same key.

## License

[GPL-3.0](LICENSE). The packages also contain FFmpeg and other libraries, listed in [THIRD_PARTY.md](THIRD_PARTY.md).
