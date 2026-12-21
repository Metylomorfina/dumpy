"""Window for batch-compressing selected files or folders with format choice and a progress bar."""
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import presets
import ui
from lang import tr, tr_option

IMAGE_FILES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".heic", ".heif", ".avif"}


def format_label(option):
    """Human-readable format name in the current language for dropdown menus."""
    name, rest = option.split(": ")
    parts = []
    for part in rest.split(", "):
        if part == "lossless":
            parts.append(tr("lossless"))
        elif part.startswith("loss "):
            parts.append(tr("loss: {}").format(tr_option(part.removeprefix("loss "))))
        elif part.startswith("time "):
            parts.append(tr("time {}").format(tr_option(part.removeprefix("time "))))
        else:
            parts.append(tr_option(part))
    return f"{tr_option(name)} — {', '.join(parts)}"


def is_hidden(path, root=None):
    parts = path.relative_to(root).parts if root else (path.name,)
    return any(part.startswith(".") for part in parts)


def collect_files(picked_files, picked_folders, recursive, video_files):
    """Returns deduplicated supported image and video paths in a stable order."""
    supported = IMAGE_FILES | set(video_files)
    found = []
    for path in picked_files:
        p = Path(path)
        if p.is_file() and p.suffix.lower() in supported and not p.name.endswith(".raw.mkv"):
            found.append(p)
    for folder in picked_folders:
        root = Path(folder)
        if not root.is_dir():
            continue
        entries = root.rglob("*") if recursive else root.iterdir()
        for p in sorted(entries):
            if p.is_file() and not is_hidden(p, root) and p.suffix.lower() in supported and not p.name.endswith(".raw.mkv"):
                found.append(p)
    return list(dict.fromkeys(found))


def format_size(size_bytes):
    if size_bytes >= 1e9:
        return f"{size_bytes / 1e9:.2f} GB"
    if size_bytes >= 1e6:
        return f"{size_bytes / 1e6:.1f} MB"
    if size_bytes >= 1e3:
        return f"{size_bytes / 1e3:.0f} KB"
    return f"{size_bytes} B"


def estimate_text(spec):
    saving, loss, time_est = presets.estimate(spec)
    loss_part = tr("lossless") if loss == "none" else tr("loss: {}").format(tr_option(loss))
    return f"{tr_option(saving)}, {loss_part}, {tr('time {}').format(time_est)}"


AUDIO_LABELS = {
    "aac": "AAC 256k",
    "opus": "Opus 192k (MKV)",
    "copy": "Copy original",
    "none": "No sound",
}


class BatchWindow:
    def __init__(self, root, image_formats, video_formats, video_files, default_image, default_video, default_folder,
                 compress_fn, custom_presets=None, on_presets_changed=None, on_close=None):
        self.image_formats = list(image_formats)
        self.video_formats = list(video_formats)
        self.video_files = set(video_files)
        self.image_fmt = default_image
        self.video_fmt = default_video
        self.folder = default_folder
        self.compress_fn = compress_fn
        self.custom_presets = {k: presets.normalize(v) for k, v in (custom_presets or {}).items()}
        self.on_presets_changed = on_presets_changed
        self.on_close = on_close
        self.active_custom_name = None  # name of selected saved custom preset, or None
        self.custom_open = False
        self.custom_spec = dict(presets.DEFAULT_PRESET)

        self.picked_files = []
        self.picked_folders = []
        self.files = []
        self.running = False
        self.cancel = threading.Event()
        self.events = queue.Queue()
        self.stats = {"compressed": 0, "skipped": 0, "errors": 0, "before": 0, "after": 0, "done": 0}

        self.window = top = tk.Toplevel(root)
        top.withdraw()
        top.title(tr("Compress files"))
        top.resizable(False, False)
        top["bg"] = ui.BG
        top.protocol("WM_DELETE_WINDOW", self.close)
        top.bind("<Escape>", lambda e: not self.running and self.close())

        f = ui.frame(top, padx=ui.px(18), pady=ui.px(16))
        f.grid()
        f.columnconfigure(0, weight=1)

        # --- Sources toolbar ---
        bar = ui.frame(f)
        bar.grid(row=0, column=0, sticky="ew")
        bar.columnconfigure(3, weight=1)
        self.add_files_btn = ui.Button(bar, tr("Add files…"), self.add_files)
        self.add_files_btn.grid(row=0, column=0, padx=(0, ui.px(8)))
        self.add_folder_btn = ui.Button(bar, tr("Add folder…"), self.add_folder)
        self.add_folder_btn.grid(row=0, column=1, padx=(0, ui.px(8)))
        self.clear_btn = ui.Button(bar, tr("Clear"), self.clear_files)
        self.clear_btn.grid(row=0, column=2)
        self.subfolders = tk.BooleanVar(value=True)
        self.subfolders_switch = ui.Switch(bar, tr("Include subfolders"), self.subfolders, self.refresh_files)
        self.subfolders_switch.grid(row=0, column=4, sticky="e", padx=(ui.px(16), 0))

        self.summary = ui.label(f, "", ui.MUTED, anchor="w")
        self.summary.grid(row=1, column=0, sticky="ew", pady=(ui.px(10), ui.px(6)))

        # --- File list ---
        list_wrap = ui.frame(f, ui.CARD, padx=ui.px(8), pady=ui.px(6))
        list_wrap.grid(row=2, column=0, sticky="ew")
        list_wrap.columnconfigure(0, weight=1)
        self.listbox = tk.Listbox(
            list_wrap, bg=ui.CARD, fg=ui.TEXT, selectbackground=ui.CONTROL, selectforeground=ui.TEXT,
            highlightthickness=0, bd=0, activestyle="none", height=8, width=68, font=ui.font())
        self.listbox.grid(row=0, column=0, sticky="nsew")
        self.scroll = tk.Scrollbar(list_wrap, orient="vertical", command=self.listbox.yview, bg=ui.CARD,
                                   troughcolor=ui.CARD)
        self.scroll.grid(row=0, column=1, sticky="ns")
        self.scroll.grid_remove()
        self.listbox.configure(yscrollcommand=self.scroll.set)

        # --- Format & destination settings ---
        opts = ui.frame(f)
        opts.grid(row=3, column=0, sticky="ew", pady=(ui.px(12), 0))
        opts.columnconfigure(1, weight=1)

        ui.label(opts, tr("Images")).grid(row=0, column=0, sticky="w", pady=ui.px(4), padx=(0, ui.px(14)))
        self.image_menu = ui.Menu(opts, self.image_items, 440)
        self.image_menu.text = format_label(self.image_fmt)
        self.image_menu.grid(row=0, column=1, columnspan=2, sticky="ew", pady=ui.px(4))

        ui.label(opts, tr("Videos")).grid(row=1, column=0, sticky="w", pady=ui.px(4), padx=(0, ui.px(14)))
        self.video_menu = ui.Menu(opts, self.video_items, 350)
        self.video_menu.text = format_label(self.video_fmt)
        self.video_menu.grid(row=1, column=1, sticky="ew", pady=ui.px(4))
        self.custom_btn = ui.Button(opts, tr("Custom…"), self.toggle_custom)
        self.custom_btn.grid(row=1, column=2, sticky="e", padx=(ui.px(10), 0), pady=ui.px(4))

        # --- Expandable custom video preset panel (HandBrake-style) ---
        self.custom_panel = ui.frame(opts, ui.CARD, padx=ui.px(12), pady=ui.px(10))
        self.custom_panel.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(ui.px(4), ui.px(6)))
        self.custom_panel.columnconfigure(1, weight=1)
        self._build_custom_panel(self.custom_panel)
        self.custom_panel.grid_remove()

        ui.label(opts, tr("Save to")).grid(row=3, column=0, sticky="w", pady=ui.px(4), padx=(0, ui.px(14)))
        self.folder_label = ui.label(opts, self.folder, ui.MUTED, wraplength=ui.px(330), anchor="w")
        self.folder_label.grid(row=3, column=1, sticky="w", pady=ui.px(4))
        self.folder_btn = ui.Button(opts, tr("Change…"), self.pick_folder)
        self.folder_btn.grid(row=3, column=2, sticky="e", padx=(ui.px(10), 0), pady=ui.px(4))

        # --- Progress bar & status ---
        prog_head = ui.frame(f)
        prog_head.grid(row=4, column=0, sticky="ew", pady=(ui.px(14), ui.px(6)))
        prog_head.columnconfigure(0, weight=1)
        self.status = ui.label(prog_head, tr("Choose files or a folder to compress."), ui.MUTED, anchor="w")
        self.status.grid(row=0, column=0, sticky="w")
        self.percent = ui.label(prog_head, "", ui.MUTED, anchor="e")
        self.percent.grid(row=0, column=1, sticky="e", padx=(ui.px(12), 0))

        self.progress = ui.Progress(f, height=10)
        self.progress.grid(row=5, column=0, sticky="ew")

        # --- Footer buttons ---
        footer = ui.frame(f)
        footer.grid(row=6, column=0, sticky="ew", pady=(ui.px(14), 0))
        footer.columnconfigure(0, weight=1)
        self.close_btn = ui.Button(footer, tr("Close"), self.close)
        self.close_btn.grid(row=0, column=1, padx=(0, ui.px(8)))
        self.start_btn = ui.Button(footer, tr("Compress"), self.start_or_stop, primary=True)
        self.start_btn.grid(row=0, column=2)

        self.editable = (self.add_files_btn, self.add_folder_btn, self.clear_btn, self.subfolders_switch,
                         self.image_menu, self.video_menu, self.custom_btn, self.folder_btn,
                         *self.custom_controls)
        self.refresh_files()
        self.tick()

    def _build_custom_panel(self, p):
        self.c_codec = tk.StringVar(value=self.custom_spec["codec"])
        self.c_encoder = tk.StringVar(value=self.custom_spec["encoder"])
        self.c_mode = tk.StringVar(value=self.custom_spec["mode"])
        self.c_container = tk.StringVar(value=self.custom_spec["container"])
        self.c_subtitles = tk.BooleanVar(value=self.custom_spec["subtitles"])
        self.c_audio = self.custom_spec["audio"]
        self.c_crf = self.custom_spec["crf"]
        self.c_bitrate = self.custom_spec["bitrate"]
        self.custom_controls = []

        # Row 0: Codec + Encoder
        r0 = ui.frame(p, ui.CARD)
        r0.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, ui.px(6)))
        ui.label(r0, tr("Codec"), ui.MUTED).grid(row=0, column=0, sticky="w", padx=(0, ui.px(8)))
        cb = ui.tab_bar(r0)
        cb.grid(row=0, column=1, sticky="w", padx=(0, ui.px(16)))
        for i, (val, lbl) in enumerate((("h265", "H.265"), ("h264", "H.264"), ("av1", "AV1"), ("vp9", "VP9"))):
            t = ui.Tab(cb, lbl, self.c_codec, val, self.on_custom_changed)
            t.grid(row=0, column=i)
            self.custom_controls.append(t)
        ui.label(r0, tr("Encoder"), ui.MUTED).grid(row=0, column=2, sticky="w", padx=(0, ui.px(8)))
        eb = ui.tab_bar(r0)
        eb.grid(row=0, column=3, sticky="w")
        self.enc_tabs = {}
        for i, (val, lbl) in enumerate((("gpu", "GPU"), ("cpu", "CPU"))):
            t = ui.Tab(eb, lbl, self.c_encoder, val, self.on_custom_changed)
            t.grid(row=0, column=i)
            self.enc_tabs[val] = t
            self.custom_controls.append(t)

        # Row 1: Quality mode (CRF / Bitrate) + value -/+
        r1 = ui.frame(p, ui.CARD)
        r1.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, ui.px(6)))
        ui.label(r1, tr("Quality"), ui.MUTED).grid(row=0, column=0, sticky="w", padx=(0, ui.px(8)))
        mb = ui.tab_bar(r1)
        mb.grid(row=0, column=1, sticky="w", padx=(0, ui.px(12)))
        for i, (val, lbl) in enumerate((("crf", "CRF"), ("bitrate", tr("Bitrate")))):
            t = ui.Tab(mb, lbl, self.c_mode, val, self.on_custom_changed)
            t.grid(row=0, column=i)
            self.custom_controls.append(t)
        self.minus_btn = ui.Button(r1, "−", lambda: self.step_value(-1), width=32)
        self.minus_btn.grid(row=0, column=2, padx=(0, ui.px(4)))
        self.val_var = tk.StringVar(value=str(self.c_bitrate))
        self.val_entry = tk.Entry(r1, textvariable=self.val_var, width=5, justify="center",
                                  bg=ui.CONTROL, fg=ui.TEXT, insertbackground=ui.TEXT, bd=0,
                                  highlightthickness=1, highlightbackground=ui.HOVER, font=ui.font())
        self.val_entry.grid(row=0, column=3, ipady=ui.px(4), padx=(0, ui.px(4)))
        self.val_entry.bind("<FocusOut>", lambda e: self.read_value_entry())
        self.val_entry.bind("<Return>", lambda e: self.read_value_entry())
        self.plus_btn = ui.Button(r1, "+", lambda: self.step_value(1), width=32)
        self.plus_btn.grid(row=0, column=4, padx=(0, ui.px(8)))
        self.val_hint = ui.label(r1, "", ui.MUTED)
        self.val_hint.grid(row=0, column=5, sticky="w")
        self.custom_controls.extend((self.minus_btn, self.plus_btn))

        # Row 2: Container + Audio + Subtitles
        r2 = ui.frame(p, ui.CARD)
        r2.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, ui.px(8)))
        ui.label(r2, tr("Container"), ui.MUTED).grid(row=0, column=0, sticky="w", padx=(0, ui.px(8)))
        ctb = ui.tab_bar(r2)
        ctb.grid(row=0, column=1, sticky="w", padx=(0, ui.px(12)))
        for i, (val, lbl) in enumerate(((".mp4", "MP4"), (".mkv", "MKV"))):
            t = ui.Tab(ctb, lbl, self.c_container, val, self.on_custom_changed)
            t.grid(row=0, column=i)
            self.custom_controls.append(t)
        ui.label(r2, tr("Sound"), ui.MUTED).grid(row=0, column=2, sticky="w", padx=(0, ui.px(6)))
        self.audio_menu = ui.Menu(r2, self.audio_items, 145)
        self.audio_menu.grid(row=0, column=3, sticky="w", padx=(0, ui.px(12)))
        self.sub_switch = ui.Switch(r2, tr("Keep subtitles"), self.c_subtitles, self.on_custom_changed)
        self.sub_switch.grid(row=0, column=4, sticky="w")
        self.custom_controls.extend((self.audio_menu, self.sub_switch))

        # Row 3: Live estimate (saving, quality loss, encoding time)
        self.custom_estimate = ui.label(p, "", ui.MUTED, anchor="w")
        self.custom_estimate.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, ui.px(8)))

        # Row 4: Save / Delete custom preset
        r3 = ui.frame(p, ui.CARD)
        r3.grid(row=4, column=0, columnspan=2, sticky="ew")
        r3.columnconfigure(1, weight=1)
        ui.label(r3, tr("Preset name"), ui.MUTED).grid(row=0, column=0, sticky="w", padx=(0, ui.px(8)))
        self.preset_name = tk.StringVar(value="")
        self.name_entry = tk.Entry(r3, textvariable=self.preset_name, bg=ui.CONTROL, fg=ui.TEXT,
                                   insertbackground=ui.TEXT, bd=0, highlightthickness=1,
                                   highlightbackground=ui.HOVER, font=ui.font())
        self.name_entry.grid(row=0, column=1, sticky="ew", ipady=ui.px(4), padx=(0, ui.px(8)))
        self.save_preset_btn = ui.Button(r3, tr("Save preset"), self.save_custom_preset)
        self.save_preset_btn.grid(row=0, column=2, padx=(0, ui.px(6)))
        self.del_preset_btn = ui.Button(r3, tr("Delete"), self.delete_custom_preset)
        self.del_preset_btn.grid(row=0, column=3)
        self.custom_controls.extend((self.save_preset_btn, self.del_preset_btn))
        self._sync_custom_ui()

    def audio_items(self):
        return [(tr(label), lambda k=key: self.set_audio_mode(k)) for key, label in AUDIO_LABELS.items()]

    def set_audio_mode(self, key):
        self.c_audio = key
        self.on_custom_changed()

    def step_value(self, delta):
        self.read_value_entry()
        if self.c_mode.get() == "crf":
            self.c_crf = max(0, min(51, self.c_crf + delta))
        else:
            step = 2 if self.c_bitrate >= 10 else 1
            self.c_bitrate = max(1, min(200, self.c_bitrate + delta * step))
        self.on_custom_changed()

    def read_value_entry(self):
        try:
            v = int(round(float(self.val_var.get().strip())))
        except ValueError:
            v = None
        if v is not None:
            if self.c_mode.get() == "crf":
                self.c_crf = max(0, min(51, v))
            else:
                self.c_bitrate = max(1, min(200, v))
        self.on_custom_changed()

    def _current_spec(self):
        return presets.normalize({
            "codec": self.c_codec.get(),
            "encoder": self.c_encoder.get(),
            "mode": self.c_mode.get(),
            "crf": self.c_crf,
            "bitrate": self.c_bitrate,
            "container": self.c_container.get(),
            "audio": self.c_audio,
            "subtitles": self.c_subtitles.get(),
        })

    def _load_spec_into_ui(self, spec):
        s = presets.normalize(spec)
        self.c_codec.set(s["codec"])
        self.c_encoder.set(s["encoder"])
        self.c_mode.set(s["mode"])
        self.c_crf = s["crf"]
        self.c_bitrate = s["bitrate"]
        self.c_container.set(s["container"])
        self.c_audio = s["audio"]
        self.c_subtitles.set(s["subtitles"])
        self._sync_custom_ui()

    def _sync_custom_ui(self):
        s = self._current_spec()
        if s["encoder"] != self.c_encoder.get():
            self.c_encoder.set(s["encoder"])
        gpu_ok = s["codec"] in ("h265", "h264")
        self.enc_tabs["gpu"].state(["!disabled" if gpu_ok and not self.running else "disabled"])
        if s["mode"] == "crf":
            self.val_var.set(str(s["crf"]))
            self.val_hint["text"] = tr("(lower = better quality)")
        else:
            self.val_var.set(str(s["bitrate"]))
            self.val_hint["text"] = "Mb/s"
        self.audio_menu.text = tr(AUDIO_LABELS[s["audio"]])
        mkv = s["container"] == ".mkv"
        if not mkv and self.c_subtitles.get():
            self.c_subtitles.set(False)
        self.sub_switch.state(["!disabled" if mkv and not self.running else "disabled"])
        self.del_preset_btn.state(["!disabled" if self.active_custom_name and not self.running else "disabled"])
        self.custom_estimate["text"] = tr("Estimate: {}").format(estimate_text(s))

    def on_custom_changed(self):
        self.custom_spec = self._current_spec()
        self._sync_custom_ui()
        if self.custom_open:
            self.video_fmt = dict(self.custom_spec)
            prefix = f"★ {self.active_custom_name} — " if self.active_custom_name else f"{tr('Custom')} — "
            self.video_menu.text = f"{prefix}{presets.describe(self.custom_spec)} ({estimate_text(self.custom_spec)})"

    def toggle_custom(self):
        self.custom_open = not self.custom_open
        if self.custom_open:
            self.custom_panel.grid()
            self.custom_btn.text = tr("Hide")
            self.on_custom_changed()
        else:
            self.custom_panel.grid_remove()
            self.custom_btn.text = tr("Custom…")

    def save_custom_preset(self):
        self.read_value_entry()
        name = self.preset_name.get().strip() or presets.describe(self.custom_spec)
        self.custom_presets[name] = dict(self.custom_spec)
        self.active_custom_name = name
        self.preset_name.set(name)
        if self.on_presets_changed:
            self.on_presets_changed(dict(self.custom_presets))
        self.video_fmt = dict(self.custom_spec)
        self.video_menu.text = f"★ {name} — {presets.describe(self.custom_spec)} ({estimate_text(self.custom_spec)})"
        self._sync_custom_ui()
        if not self.running:
            self.status["text"] = tr("Saved preset: {}").format(name)

    def delete_custom_preset(self):
        name = self.active_custom_name
        if not name or name not in self.custom_presets:
            return
        del self.custom_presets[name]
        self.active_custom_name = None
        self.preset_name.set("")
        if self.on_presets_changed:
            self.on_presets_changed(dict(self.custom_presets))
        self.set_video_format(self.video_formats[0])
        self._sync_custom_ui()
        if not self.running:
            self.status["text"] = tr("Deleted preset: {}").format(name)

    def show(self):
        top = self.window
        ui.center(top)
        top.deiconify()
        ui.dress(top)
        top.lift()
        top.focus_force()

    def image_items(self):
        groups = [
            (tr("WebP (lossless)"), [f for f in self.image_formats if f.startswith("WebP")]),
            (tr("AVIF (smallest files)"), [f for f in self.image_formats if f.startswith("AVIF")]),
        ]
        items = []
        for title, fmts in groups:
            if not fmts:
                continue
            if items:
                items.append(None)
            items.append((title, None))
            for fmt in fmts:
                items.append((format_label(fmt), lambda f=fmt: self.set_image_format(f)))
        return items

    def video_items(self):
        groups = [
            ("H.264", [f for f in self.video_formats if f.startswith("H.264")]),
            ("H.265 (HEVC)", [f for f in self.video_formats if f.startswith("H.265")]),
            ("AV1 / VP9", [f for f in self.video_formats if not f.startswith(("H.264", "H.265"))]),
        ]
        items = []
        for title, fmts in groups:
            if not fmts:
                continue
            if items:
                items.append(None)
            items.append((title, None))
            for fmt in fmts:
                items.append((format_label(fmt), lambda f=fmt: self.set_video_format(f)))
        if self.custom_presets:
            items.append(None)
            items.append((tr("Saved presets"), None))
            for name, spec in self.custom_presets.items():
                items.append((f"★ {name} — {presets.describe(spec)} ({estimate_text(spec)})",
                              lambda n=name: self.select_custom_preset(n)))
        items.append(None)
        items.append((tr("Custom settings…"), self.open_custom_panel))
        return items

    def open_custom_panel(self):
        if not self.custom_open:
            self.toggle_custom()

    def select_custom_preset(self, name):
        spec = self.custom_presets[name]
        self.active_custom_name = name
        self.preset_name.set(name)
        self.custom_spec = dict(spec)
        self._load_spec_into_ui(spec)
        self.video_fmt = dict(spec)
        self.video_menu.text = f"★ {name} — {presets.describe(spec)} ({estimate_text(spec)})"

    def set_image_format(self, fmt):
        self.image_fmt = fmt
        self.image_menu.text = format_label(fmt)

    def set_video_format(self, fmt):
        self.active_custom_name = None
        self.video_fmt = fmt
        self.video_menu.text = format_label(fmt)
        if self.custom_open:
            self.custom_open = False
            self.custom_panel.grid_remove()
            self.custom_btn.text = tr("Custom…")
        self._sync_custom_ui()

    def pick_folder(self):
        folder = filedialog.askdirectory(parent=self.window, initialdir=self.folder)
        if folder:
            self.folder = folder
            self.folder_label["text"] = folder

    def add_files(self):
        exts = " ".join(f"*{e}" for e in sorted(IMAGE_FILES | self.video_files))
        paths = filedialog.askopenfilenames(
            parent=self.window,
            filetypes=[(tr("Images and videos"), exts), (tr("All files"), "*.*")])
        if paths:
            self.picked_files.extend(Path(p) for p in paths)
            self.refresh_files()

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self.window)
        if folder:
            p = Path(folder)
            if p not in self.picked_folders:
                self.picked_folders.append(p)
            self.refresh_files()

    def clear_files(self):
        self.picked_files.clear()
        self.picked_folders.clear()
        self.refresh_files()

    def refresh_files(self):
        self.files = collect_files(self.picked_files, self.picked_folders, self.subfolders.get(), self.video_files)
        self.listbox.delete(0, tk.END)
        images = videos = total_size = 0
        for p in self.files:
            if p.suffix.lower() in self.video_files:
                videos += 1
            else:
                images += 1
            try:
                size = p.stat().st_size
            except OSError:
                size = 0
            total_size += size
            self.listbox.insert(tk.END, f"{p.name}  ({format_size(size)})")
        if self.files:
            self.summary["text"] = tr("Files: {} ({} images, {} videos) — {}").format(
                len(self.files), images, videos, format_size(total_size))
        else:
            self.summary["text"] = tr("No supported files selected.")
        self.scroll.grid() if len(self.files) > 8 else self.scroll.grid_remove()
        self.progress.value = 0.0
        self.percent["text"] = ""
        if not self.running:
            self.status["text"] = tr("Ready to compress.") if self.files else tr("Choose files or a folder to compress.")
            self.clear_btn.state(["!disabled" if self.files else "disabled"])
            self.start_btn.state(["!disabled" if self.files else "disabled"])

    def set_running(self, on):
        self.running = on
        state = ["disabled" if on else "!disabled"]
        for widget in self.editable:
            widget.state(state)
        for entry in (self.val_entry, self.name_entry):
            entry.configure(state="disabled" if on else "normal")
        self.close_btn.state(state)
        if not on:
            self._sync_custom_ui()
        if on:
            self.start_btn.primary = False
            self.start_btn.text = tr("Stop")
            self.start_btn.state(["!disabled"])
        else:
            self.start_btn.primary = True
            self.start_btn.text = tr("Compress")
            self.start_btn.state(["!disabled" if self.files else "disabled"])
            self.clear_btn.state(["!disabled" if self.files else "disabled"])

    def start_or_stop(self):
        if self.running:
            self.cancel.set()
            self.start_btn.state(["disabled"])
            self.status["text"] = tr("Stopping…")
            return
        if not self.files:
            return
        self.cancel.clear()
        self.stats = {"compressed": 0, "skipped": 0, "errors": 0, "before": 0, "after": 0, "done": 0}
        self.progress.value = 0.0
        self.percent["text"] = "0%"
        self.set_running(True)
        files = list(self.files)
        folder, image_fmt, video_fmt = self.folder, self.image_fmt, self.video_fmt
        threading.Thread(target=self.worker, args=(files, folder, image_fmt, video_fmt), daemon=True).start()

    def worker(self, files, folder, image_fmt, video_fmt):
        for i, src in enumerate(files):
            if self.cancel.is_set():
                self.events.put(("finish", True))
                return
            self.events.put(("start", i, src))
            try:
                outcome, summary, before, after = self.compress_fn(
                    src, folder, image_fmt, video_fmt,
                    on_progress=lambda frac, idx=i, p=src: self.events.put(("progress", idx, p, frac)),
                    cancel=self.cancel)
            except Exception as e:
                if self.cancel.is_set():
                    self.events.put(("cancelled", i, src))
                    self.events.put(("finish", True))
                    return
                self.events.put(("done", i, "error", f"{src.name}: {e}", 0, 0))
            else:
                self.events.put(("done", i, outcome, summary, before, after))
        self.events.put(("finish", False))

    def set_row(self, index, text):
        if index < self.listbox.size():
            self.listbox.delete(index)
            self.listbox.insert(index, text)

    def tick(self):
        if not self.window.winfo_exists():
            return
        total = max(1, len(self.files))
        while not self.events.empty():
            kind, *data = self.events.get()
            if kind == "start":
                i, src = data
                self.status["text"] = tr("Compressing {}/{}: {}").format(i + 1, total, src.name)
                self.set_row(i, f"… {src.name}")
                self.listbox.see(i)
            elif kind == "progress":
                i, src, frac = data
                overall = (self.stats["done"] + frac) / total
                self.progress.value = overall
                self.percent["text"] = f"{round(overall * 100)}%"
                pct = round(frac * 100)
                if not self.cancel.is_set():
                    self.status["text"] = tr("Compressing {}/{}: {} ({}%)").format(i + 1, total, src.name, pct)
                    self.set_row(i, f"… {src.name} ({pct}%)")
            elif kind == "cancelled":
                i, src = data
                self.set_row(i, f"– {src.name} ({tr('stopped')})")
            elif kind == "done":
                i, outcome, summary, before, after = data
                prefix = {"compressed": "✓ ", "skipped": "– ", "error": "✗ "}[outcome]
                self.set_row(i, prefix + summary)
                self.listbox.see(i)
                self.stats["done"] += 1
                if outcome == "compressed":
                    self.stats["compressed"] += 1
                    self.stats["before"] += before
                    self.stats["after"] += after
                elif outcome == "skipped":
                    self.stats["skipped"] += 1
                else:
                    self.stats["errors"] += 1
                fraction = self.stats["done"] / total
                self.progress.value = fraction
                self.percent["text"] = f"{round(fraction * 100)}%"
            elif kind == "finish":
                (cancelled,) = data
                self.set_running(False)
                self.status["text"] = self.finish_message(cancelled)
        self.window.after(80, self.tick)

    def finish_message(self, cancelled):
        s = self.stats
        if cancelled:
            return tr("Stopped after {}/{} files ({} compressed).").format(s["done"], len(self.files), s["compressed"])
        parts = [tr("Done: {} compressed").format(s["compressed"])]
        if s["skipped"]:
            parts.append(tr("{} skipped").format(s["skipped"]))
        if s["errors"]:
            parts.append(tr("{} failed").format(s["errors"]))
        text = ", ".join(parts)
        if s["before"] > 0:
            pct = 100 * s["after"] / s["before"] - 100
            sign = f"{pct:+.0f}%".replace("-", "−")
            text += f" — {format_size(s['before'])} → {format_size(s['after'])} ({sign})"
        return text

    def close(self):
        self.cancel.set()
        if self.on_close:
            self.on_close()
        if self.window.winfo_exists():
            self.window.destroy()
