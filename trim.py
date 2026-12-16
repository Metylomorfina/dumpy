"""Window for cutting off the beginning and the end of a video."""
import subprocess
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageTk

from lang import tr

SHORTEST = .1  # seconds
TRACK, CHOSEN, HANDLE = "#404040", "#b8b8b8", "#ffffff"


def clock(seconds):
    tenths = round(seconds * 10)
    minutes, tenths = divmod(tenths, 600)
    hours, minutes = divmod(minutes, 60)
    return (f"{hours}:{minutes:02}" if hours else f"{minutes}") + f":{tenths // 10:02}.{tenths % 10}"


def place(ends, which, time, duration):
    """New (start, end) after moving one of them; they never cross and stay within the video."""
    start, end = ends
    if which == 0:
        return max(0, min(time, end - SHORTEST)), end
    return start, min(duration, max(time, start + SHORTEST))


class Trimmer:
    def __init__(self, root, src, duration, ffmpeg, flags, on_save):
        """ffmpeg: the beginning of the command, flags: creation flags for processes, on_save(start, end)."""
        self.src, self.duration, self.ffmpeg, self.flags, self.on_save = src, duration, ffmpeg, flags, on_save
        self.ends, self.active, self.dragging = (0, duration), 0, False
        self.ready, self.shown, self.exact = 0, None, None  # exact: (time, process)
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.window = top = tk.Toplevel(root)
        top.withdraw()
        top.title(f"{tr('Trim')}: {src.name}")
        top.resizable(False, False)
        u = max(1, top.winfo_fpixels("1i") / 96)  # scaled displays on Windows
        height = min(405 * u, top.winfo_screenheight() - 260 * u)  # the handles and buttons must fit below the picture
        self.width, self.height, self.u = round(height * 16 / 9), round(height), u
        f = ttk.Frame(top, padding=16)
        f.grid()
        f.columnconfigure(0, weight=1)
        self.picture = tk.Canvas(f, width=self.width, height=self.height, bg="black", highlightthickness=0)
        self.picture.grid(row=0, column=0, columnspan=3)
        self.bar = tk.Canvas(f, width=self.width, height=round(36 * u), highlightthickness=0, cursor="sb_h_double_arrow",
                             bg=ttk.Style().lookup("TFrame", "background") or top["bg"])
        self.bar.grid(row=1, column=0, columnspan=3, pady=(12, 4))
        self.times = ttk.Label(f)
        self.times.grid(row=2, column=0, columnspan=3, sticky="w")
        self.hint = ttk.Label(f)
        self.hint.grid(row=3, column=0, sticky="w", pady=(12, 0))
        ttk.Button(f, text=tr("Cancel"), command=top.destroy).grid(row=3, column=1, padx=8, pady=(12, 0))
        self.save_button = ttk.Button(f, text=tr("Save"), command=self.save, default="active")
        self.save_button.grid(row=3, column=2, pady=(12, 0))
        self.bar.bind("<ButtonPress-1>", self.press)
        self.bar.bind("<B1-Motion>", lambda e: self.move(self.time_at(e.x)))
        self.bar.bind("<ButtonRelease-1>", lambda e: setattr(self, "dragging", False))
        for key, step in (("Left", -.1), ("Right", .1), ("Shift-Left", -1), ("Shift-Right", 1)):
            top.bind(f"<{key}>", lambda e, step=step: self.move(self.ends[self.active] + step))
        top.bind("<Return>", lambda e: self.save())
        top.bind("<Escape>", lambda e: top.destroy())
        top.bind("<Destroy>", lambda e: e.widget is top and self.clean_up())

        # Small pictures for smooth dragging. In long videos only the key frames are read, because reading everything
        # would take minutes; the exact frame is loaded separately when the handle stops.
        self.rate = min(10, 600 / duration)
        skip = ["-skip_frame", "nokey"] if duration > 120 else []
        self.previews = self.run([*skip, "-i", src], ["-vf", f"{self.fit()},fps={self.rate}:start_time=0", "-q:v", "4"],
                                 "%05d.jpg")
        self.draw()
        self.tick()

    def fit(self):
        return f"scale={self.width}:{self.height}:force_original_aspect_ratio=decrease"

    def run(self, source, args, name):
        return subprocess.Popen(
            [*self.ffmpeg, "-v", "error", "-y", *source, "-map", "0:V:0", *args, Path(self.folder.name) / name],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=self.flags)

    def show(self):
        top = self.window
        top.update_idletasks()
        top.geometry(f"+{(top.winfo_screenwidth() - top.winfo_reqwidth()) // 2}"
                     f"+{max(0, top.winfo_screenheight() - top.winfo_reqheight()) // 3}")
        top.deiconify()
        top.lift()
        top.focus_force()

    def clean_up(self):
        for process in (self.previews, self.exact and self.exact[1]):
            if process and process.poll() is None:
                process.kill()
                process.wait()
        self.folder.cleanup()

    def save(self):
        if self.ends != (0, self.duration):
            ends = self.ends
            self.window.destroy()
            self.on_save(*ends)

    # --- handles ---
    def x(self, time):
        margin = 8 * self.u
        return margin + time / self.duration * (self.width - 2 * margin)

    def time_at(self, x):
        margin = 8 * self.u
        return (x - margin) / (self.width - 2 * margin) * self.duration

    def press(self, e):
        start, end = (self.x(t) for t in self.ends)
        # with both handles in one place the side of the click decides
        self.active = int(abs(e.x - end) < abs(e.x - start) or abs(e.x - end) == abs(e.x - start) and e.x > end)
        self.dragging = True
        self.move(self.time_at(e.x))

    def move(self, time):
        self.ends = place(self.ends, self.active, time, self.duration)
        self.draw()

    def draw(self):
        u, (start, end) = self.u, (self.x(t) for t in self.ends)
        self.bar.delete("all")
        self.bar.create_rectangle(self.x(0), 14 * u, self.x(self.duration), 22 * u, fill=TRACK, width=0)
        self.bar.create_rectangle(start, 14 * u, end, 22 * u, fill=CHOSEN, width=0)
        for i, x in enumerate((start, end)):
            half = (5 if i == self.active else 3) * u  # the wider one is moved by the arrow keys
            self.bar.create_rectangle(x - half, 4 * u, x + half, 32 * u, fill=HANDLE, outline="#1e1e1e")
        self.times["text"] = tr("Start {}   End {}   Length {}").format(
            *map(clock, (*self.ends, self.ends[1] - self.ends[0])))
        self.save_button.state(["disabled" if self.ends == (0, self.duration) else "!disabled"])
        self.refresh()

    # --- preview ---
    def wanted(self):
        """The first frame that stays or the last one."""
        return self.ends[0] if self.active == 0 else max(self.ends[0], self.ends[1] - .05)

    def display(self, path):
        try:
            with Image.open(path) as im:
                self.photo = ImageTk.PhotoImage(im, master=self.window)
        except OSError:  # no frame at this time, e.g. at the very end
            return
        self.picture.delete("all")
        self.picture.create_image(self.width // 2, self.height // 2, image=self.photo)

    def refresh(self):
        number = min(int(self.wanted() * self.rate) + 1, self.ready)
        if number and self.shown not in (("exact", self.wanted()), number):
            self.shown = number
            self.display(Path(self.folder.name) / f"{number:05}.jpg")

    def tick(self):
        if not self.window.winfo_exists():
            return
        folder, working = Path(self.folder.name), self.previews.poll() is None
        before = self.ready
        # the last file may be incomplete while FFmpeg works
        while (folder / f"{self.ready + (2 if working else 1):05}.jpg").exists():
            self.ready += 1
        if self.ready != before:
            self.refresh()
        self.hint["text"] = tr("Preparing the preview… {}%").format(
            min(99, round(100 * self.ready / self.rate / self.duration))) if working else \
            tr("Arrow keys move by 0.1 s, with Shift by 1 s.")
        if self.exact and self.exact[1].poll() is not None:
            if self.exact[0] == self.wanted():
                self.shown = "exact", self.wanted()
                self.display(folder / "exact.png")
            self.exact = None
        if not self.dragging and not self.exact and self.shown != ("exact", self.wanted()):
            (folder / "exact.png").unlink(missing_ok=True)
            self.exact = self.wanted(), self.run(["-ss", f"{self.wanted():.3f}", "-i", self.src],
                                                 ["-frames:v", "1", "-vf", self.fit()], "exact.png")
        self.window.after(100, self.tick)
