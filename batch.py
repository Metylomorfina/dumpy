"""Window for batch-compressing selected files or folders with format choice and a progress bar."""
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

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


class BatchWindow:
    def __init__(self, root, image_formats, video_formats, video_files, default_image, default_video, default_folder,
                 compress_fn, on_close=None):
        self.image_formats = list(image_formats)
        self.video_formats = list(video_formats)
        self.video_files = set(video_files)
        self.image_fmt = default_image
        self.video_fmt = default_video
        self.folder = default_folder
        self.compress_fn = compress_fn
        self.on_close = on_close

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
        scroll = tk.Scrollbar(list_wrap, orient="vertical", command=self.listbox.yview, bg=ui.CARD, troughcolor=ui.CARD)
        scroll.grid(row=0, column=1, sticky="ns")
        self.listbox.configure(yscrollcommand=scroll.set)

        # --- Format & destination settings ---
        opts = ui.frame(f)
        opts.grid(row=3, column=0, sticky="ew", pady=(ui.px(12), 0))
        opts.columnconfigure(1, weight=1)

        ui.label(opts, tr("Images")).grid(row=0, column=0, sticky="w", pady=ui.px(4), padx=(0, ui.px(14)))
        self.image_menu = ui.Menu(opts, self.image_items, 440)
        self.image_menu.text = format_label(self.image_fmt)
        self.image_menu.grid(row=0, column=1, columnspan=2, sticky="ew", pady=ui.px(4))

        ui.label(opts, tr("Videos")).grid(row=1, column=0, sticky="w", pady=ui.px(4), padx=(0, ui.px(14)))
        self.video_menu = ui.Menu(opts, self.video_items, 440)
        self.video_menu.text = format_label(self.video_fmt)
        self.video_menu.grid(row=1, column=1, columnspan=2, sticky="ew", pady=ui.px(4))

        ui.label(opts, tr("Save to")).grid(row=2, column=0, sticky="w", pady=ui.px(4), padx=(0, ui.px(14)))
        self.folder_label = ui.label(opts, self.folder, ui.MUTED, wraplength=ui.px(330), anchor="w")
        self.folder_label.grid(row=2, column=1, sticky="w", pady=ui.px(4))
        self.folder_btn = ui.Button(opts, tr("Change…"), self.pick_folder)
        self.folder_btn.grid(row=2, column=2, sticky="e", padx=(ui.px(10), 0), pady=ui.px(4))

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
                         self.image_menu, self.video_menu, self.folder_btn)
        self.refresh_files()
        self.tick()

    def show(self):
        top = self.window
        ui.center(top)
        top.deiconify()
        ui.dress(top)
        top.lift()
        top.focus_force()

    def image_items(self):
        return [(format_label(fmt), lambda f=fmt: self.set_image_format(f)) for fmt in self.image_formats]

    def video_items(self):
        return [(format_label(fmt), lambda f=fmt: self.set_video_format(f)) for fmt in self.video_formats]

    def set_image_format(self, fmt):
        self.image_fmt = fmt
        self.image_menu.text = format_label(fmt)

    def set_video_format(self, fmt):
        self.video_fmt = fmt
        self.video_menu.text = format_label(fmt)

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
        self.close_btn.state(state)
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
