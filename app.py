"""Zrzuty i nagrania ekranu zapisywane od razu w oszczędnym formacie (Windows, macOS)."""
import json
import queue
import re
import subprocess
import sys
import tempfile
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import imageio_ffmpeg
import pillow_heif
from PIL import Image, ImageGrab

import system
from corner import Corner

pillow_heif.register_heif_opener()

MAC = sys.platform == "darwin"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
if MAC:
    from menubar import MenuBar, activate
else:
    from tray import MenuBar
NO_WINDOW = 0 if MAC else subprocess.CREATE_NO_WINDOW
# konwersja w tle z niskim priorytetem, żeby nie spowalniała komputera
NICE = ["nice", "-n", "10"] if MAC else []
LOW_PRIORITY = 0 if MAC else subprocess.BELOW_NORMAL_PRIORITY_CLASS
CONFIG = Path.home() / ".dumpy.json"

# Prognozy to pomiary z ekranu 4096×2560 (macOS, i7-9750H): zrzuty względem PNG, nagrania względem
# surowego zapisu, czas jako krotność długości nagrania.
# Pillow AVIF quality=100 nie jest bezstratny, a prawdziwy AVIF lossless wychodzi większy niż WebP.
IMAGE = {
    "WebP: ok. −45 do −65%, bez strat": (".webp", {"lossless": True, "quality": 80, "method": 4}),
    "AVIF 95: ok. −80 do −90%, strata niewidoczna": (".avif", {"quality": 95, "subsampling": "4:4:4"}),
    "AVIF 80: ok. −90 do −99%, strata mała": (".avif", {"quality": 80, "subsampling": "4:4:4"}),
}
VIDEO = {
    "H.264 szybki (MKV): ok. −75%, bez strat, czas 1–2×": (
        ".mkv", "-c:v libx264rgb -preset veryfast -qp 0"),
    "H.264 mocny (MKV): ok. −80 do −85%, bez strat, czas 2–4×": (
        ".mkv", "-c:v libx264rgb -preset slow -qp 0"),
    "H.264 maks. (MKV): ok. −90%, bez strat, czas 4–7×": (
        ".mkv", "-c:v libx264rgb -preset veryslow -qp 0"),
    "VP9 (WebM): ok. −60%, bez strat, czas 1–2×": (
        ".webm", "-c:v libvpx-vp9 -lossless 1 -pix_fmt gbrp -row-mt 1 -tile-columns 3 "
                 "-deadline realtime -cpu-used 5"),
    "AV1 (MP4): ok. −98%, strata mała, czas 6–9×": (
        ".mp4", "-c:v libaom-av1 -pix_fmt yuv420p -crf 24 -b:v 0 -cpu-used 6 -row-mt 1 -tiles 4x2"),
}
VIDEO_FILES = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".mpg", ".mpeg", ".ts", ".mts"}


def load_config():
    cfg = {"image": next(iter(IMAGE)), "video": next(iter(VIDEO)),
           "folder": str(Path.home() / "Pictures" / "Dumpy"),
           "hotkeys": dict(system.DEFAULT_HOTKEYS)}
    try:
        saved = json.loads(CONFIG.read_text("utf-8"))
        for key, valid in (("image", IMAGE), ("video", VIDEO), ("folder", None)):
            value = saved.get(key)
            if isinstance(value, str) and value and (valid is None or value in valid):
                cfg[key] = value
        hotkeys = {k: c for k, c in saved.get("hotkeys", {}).items()
                   if k in cfg["hotkeys"] and system.valid_combo(c)}
        merged = cfg["hotkeys"] | hotkeys
        if len(set(merged.values())) == len(merged):
            cfg["hotkeys"] = merged
    except (OSError, ValueError, AttributeError):
        pass
    return cfg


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
    except Exception:  # np. WebP ma limit 16383 px: lepszy PNG niż utracony zrzut
        dst.unlink(missing_ok=True)
        dst = dst.with_suffix(".png")
        im.save(dst, icc_profile=icc)
    return dst


def encode(src, dst, args):
    r = subprocess.run(
        [*NICE, FFMPEG, "-v", "error", "-y", "-i", src, "-fps_mode", "passthrough", *args, dst],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
        creationflags=NO_WINDOW | LOW_PRIORITY)
    if r.returncode:
        dst.unlink(missing_ok=True)
        raise RuntimeError(f"Konwersja nie powiodła się, oryginał zostaje: {src}\n{r.stderr[-500:]}")


def convert_video(raw, fmt):
    """Kasuje surowe nagranie dopiero po udanej konwersji."""
    ext, args = VIDEO[fmt]
    dst = raw.with_name(raw.name.removesuffix(".raw.mkv") + ext)
    encode(raw, dst, args.split())
    raw.unlink()
    return dst


def compress_file(src, folder, image_fmt, video_fmt):
    """Kompresuje upuszczony plik do folderu; oryginału nigdy nie rusza. Zwraca opis wyniku."""
    if not src.is_file():
        raise RuntimeError(f"To nie jest plik: {src}")
    is_video = src.suffix.lower() in VIDEO_FILES
    ext, options = VIDEO[video_fmt] if is_video else IMAGE[image_fmt]
    dst = reserve_path(folder, src.stem, ext)
    heic, note = False, ""
    try:
        if is_video:
            compress_video(src, dst, options)
        else:
            heic, bits = compress_image(src, dst, options)
            if bits > 8:
                note = f", kolor {bits}→8 bitów"
        before, after = src.stat().st_size, dst.stat().st_size
    except BaseException:
        dst.unlink(missing_ok=True)
        raise
    if after >= before and not heic:  # HEIC zamienia się też dla zgodności, nie tylko dla miejsca
        dst.unlink()
        return f"{src.name}: w tym formacie byłby większy, zostaje oryginał"
    return f"{dst.name}: {before / 1e6:.2f} → {after / 1e6:.2f} MB ({100 * after / before - 100:+.0f}%{note})".replace("(-", "(−")


def reserve_path(folder, stem, ext):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        dst = folder / (stem + (f" ({n})" if n > 1 else "") + ext)
        try:
            dst.touch(exist_ok=False)  # nigdy nie nadpisuje, także gdy dwa pliki idą równolegle
            return dst
        except FileExistsError:
            n += 1


def compress_image(src, dst, options):
    """Zwraca (czy źródło to HEIC, głębia koloru źródła)."""
    with Image.open(src) as im:
        frames = getattr(im, "n_frames", 1)
        if im.mode not in ("1", "L", "LA", "P", "RGB", "RGBA") or "16" in str(im.tile) \
                or (im.format == "TIFF" and frames > 1):
            raise RuntimeError(f"{src.name}: obraz 16-bitowy, CMYK lub wielostronicowy straciłby dane, pomijam")
        im.save(dst, icc_profile=im.info.get("icc_profile"), exif=im.info.get("exif") or b"",
                save_all=frames > 1 and im.format in ("GIF", "PNG", "WEBP", "AVIF"), **options)
        return im.format == "HEIF", im.info.get("bit_depth", 8)


def compress_video(src, dst, args):
    info = subprocess.run([FFMPEG, "-hide_banner", "-i", src], stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, errors="replace", creationflags=NO_WINDOW).stderr
    if not re.search(r"Video: [^\n]*?, (gbr|rgb|bgr|argb|abgr|pal8)", info):
        # zwykłe filmy są w YUV, przejście na RGB zmieniłoby piksele
        args = args.replace("libx264rgb", "libx264").replace("-pix_fmt gbrp ", "")
    audio = ["-c:a", "libopus", "-b:a", "192k"] if dst.suffix == ".webm" else ["-c:a", "copy"]
    # -fs: gdy wynik dogoni rozmiar oryginału, nie ma sensu kodować dalej (compress_file go odrzuci)
    encode(src, dst, ["-map", "0:V:0", "-map", "0:a?", *args.split(), *audio,
                      "-fs", str(src.stat().st_size)])


def start_recording(raw, log):
    # shortcut: macOS nagrywa tylko główny ekran i nic nie nagrywa dźwięku, dodać wybór gdy będzie potrzebny
    source = (["-f", "avfoundation", "-pixel_format", "bgr0", "-capture_cursor", "1",
               "-framerate", "30", "-i", "Capture screen 0:none"] if MAC else
              ["-f", "gdigrab", "-framerate", "30", "-i", "desktop"])
    return subprocess.Popen(
        [FFMPEG, "-v", "error", "-y", *source, "-c:v", "libx264rgb", "-preset", "ultrafast",
         "-qp", "0", raw],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log, creationflags=NO_WINDOW)


class App:
    def __init__(self, root, clicks):
        self.root = root
        self.cfg = load_config()
        self.pool = ThreadPoolExecutor(2)  # przy zamykaniu Python czeka, aż zapisy się skończą
        self.results = queue.Queue()
        self.pending = 0
        self.rec = None
        self.shooting = False

        root.title("Dumpy")
        root.resizable(False, False)
        tabs = ttk.Notebook(root)
        tabs.grid(padx=12, pady=(12, 0), sticky="nsew")
        f = ttk.Frame(tabs, padding=16)
        tabs.add(f, text="Ogólne")
        tabs.add(self.hotkeys_tab(tabs), text="Skróty")
        self.buttons = [
            ttk.Button(f, text="Cały ekran", command=lambda: self.shoot(self.grab_full)),
            ttk.Button(f, text="Zaznacz obszar", command=lambda: self.shoot(self.grab_region)),
        ]
        self.rec_button = ttk.Button(f, text="Nagrywaj", command=self.toggle_recording)
        for i, b in enumerate([*self.buttons, self.rec_button]):
            b.grid(row=0, column=i, padx=4, pady=(0, 12), sticky="ew")
        for row, key, label, options in (
                (1, "image", "Zrzuty (wobec PNG)", IMAGE),
                (2, "video", "Nagrania (wobec surowych)", VIDEO)):
            ttk.Label(f, text=label).grid(row=row, column=0, sticky="w", padx=4)
            box = ttk.Combobox(f, values=list(options), state="readonly", width=52)
            box.set(self.cfg[key])
            box.bind("<<ComboboxSelected>>", lambda e, k=key: self.set_config(k, e.widget.get()))
            box.grid(row=row, column=1, columnspan=2, pady=3, sticky="ew")
        ttk.Button(f, text="Folder…", command=self.pick_folder).grid(row=3, column=0, padx=4, sticky="ew")
        self.folder = ttk.Label(f, text=self.cfg["folder"], wraplength=360)
        self.folder.grid(row=3, column=1, columnspan=2, sticky="w")
        self.status = ttk.Label(root, text="Pliki możesz też przeciągnąć w lewy dolny róg ekranu.", wraplength=480)
        self.autostart = tk.BooleanVar(value=system.autostart_enabled())
        box = ttk.Checkbutton(f, text="Uruchamiaj po zalogowaniu", variable=self.autostart,
                              command=self.toggle_autostart)
        box.grid(row=4, column=0, columnspan=3, sticky="w", padx=4, pady=(12, 0))
        if not getattr(sys, "frozen", False):  # z kodu nie ma czego wpisać do autostartu
            box.state(["disabled"])
        self.status.grid(sticky="w", padx=16, pady=12)
        root.protocol("WM_DELETE_WINDOW", self.hide_window)
        self.clicks = clicks  # menu i skróty klawiszowe, obsługuje je tick
        self.actions = {
            "full": lambda: self.shoot(self.grab_full), "region": lambda: self.shoot(self.grab_region),
            "record": self.toggle_recording, "settings": self.show_window, "quit": self.close}
        self.menubar = MenuBar(self.clicks.put, [
            *self.HOTKEY_ACTIONS.items(), None, ("settings", "Ustawienia…"), None, ("quit", "Zakończ Dumpy")])
        if CONFIG.exists():
            root.withdraw()
        else:  # pierwsze uruchomienie: pokaż okno, bo samej ikony łatwo nie zauważyć
            self.save_config()
        if MAC:
            root.createcommand("tk::mac::Quit", self.close)
            # ponowne otwarcie aplikacji z Findera pokazuje ustawienia
            root.createcommand("tk::mac::ReopenApplication", self.show_window)
        self.hotkeys = system.Hotkeys(self.clicks.put)
        taken = self.hotkeys.set(self.cfg["hotkeys"])
        if taken:
            self.status["text"] = "Skróty zajęte przez inny program: " + ", ".join(
                self.cfg["hotkeys"][k] for k in taken)
        self.menubar.set_hotkeys(self.cfg["hotkeys"])
        self.drops = queue.Queue()  # upuszczenie przychodzi spoza pętli Tk, obsługuje je tick
        self.corner = Corner(root, self.drops.put)
        self.tick()

    HOTKEY_ACTIONS = {"full": "Zrzut całego ekranu", "region": "Zrzut obszaru", "record": "Nagrywaj ekran"}

    def hotkeys_tab(self, parent):
        f = ttk.Frame(parent, padding=16)
        self.capturing = None
        self.hotkey_buttons = {}
        for row, (key, title) in enumerate(self.HOTKEY_ACTIONS.items()):
            ttk.Label(f, text=title).grid(row=row, column=0, sticky="w", padx=(4, 24), pady=3)
            b = ttk.Button(f, text=self.cfg["hotkeys"][key], width=28, command=lambda k=key: self.start_capture(k))
            b.grid(row=row, column=1, pady=3)
            self.hotkey_buttons[key] = b
        ttk.Label(f, text="Kliknij skrót, a potem wciśnij nowy. Esc anuluje.").grid(
            row=3, column=0, columnspan=2, sticky="w", padx=4, pady=(12, 0))
        self.root.bind("<KeyPress>", self.capture_key)
        self.root.bind("<FocusOut>", lambda e: e.widget is self.root and self.end_capture())
        return f

    def start_capture(self, key):
        self.end_capture()
        self.hotkeys.set({})  # inaczej obecne skróty zadziałałyby zamiast dać się odczytać
        self.capturing = key
        self.hotkey_buttons[key]["text"] = "Wciśnij nowy skrót…"
        self.root.focus_force()

    def capture_key(self, event):
        if not self.capturing:
            return None
        combo = system.combo_from_event(event)
        if event.keysym == "Escape":
            self.end_capture()
        elif combo and not system.valid_combo(combo):
            self.status["text"] = f"{combo}: dodaj {'Cmd, Ctrl lub Option' if MAC else 'Ctrl lub Alt'}"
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
            self.status["text"] = f"{combo} jest już użyty w Dumpy"
            new = old
        if key in self.hotkeys.set(new) and combo:
            self.status["text"] = f"{combo} jest zajęty przez inny program"
            new = old
            self.hotkeys.set(old)
        if new != old:
            self.set_config("hotkeys", new)
            self.status["text"] = f"{self.HOTKEY_ACTIONS[key]}: {combo}"
        self.hotkey_buttons[key]["text"] = new[key]
        self.menubar.set_hotkeys(new)

    def show_window(self):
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
            self.error(f"Nie udało się zmienić autostartu: {e}")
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

    def submit(self, fn, *args):
        self.pending += 1
        self.status["text"] = "Zapisuję…"
        self.pool.submit(fn, *args).add_done_callback(self.results.put)

    def tick(self):
        while not self.results.empty():
            done = self.results.get()
            self.pending -= 1
            if done.exception():
                self.error(str(done.exception()))
                self.status["text"] = "Błąd zapisu"
            else:
                result = done.result()
                if isinstance(result, str):  # plik upuszczony w rogu
                    self.status["text"] = result
                else:
                    self.status["text"] = f"{result.name}: {result.stat().st_size / 1e6:.2f} MB"
                if not self.rec:  # nie wchodzi w kadr nagrania
                    self.corner.message(self.status["text"])
            if self.pending:
                self.status["text"] += "  (zapisuję kolejne…)"
        if self.rec and self.rec[0].poll() is not None:  # ffmpeg padł sam
            self.stop_recording()
        while not self.drops.empty():
            paths = self.drops.get()
            for path in paths:
                self.submit(compress_file, Path(path), self.cfg["folder"], self.cfg["image"], self.cfg["video"])
            self.corner.message(f"Kompresuję, plików: {len(paths)}")
        self.corner.tick()
        self.root.after(100, self.tick)
        if not self.clicks.empty():  # na końcu, bo "Zakończ" niszczy okno
            self.actions[self.clicks.get()]()

    # --- zrzuty ---
    def shoot(self, grab):
        if self.rec or self.shooting:  # skrót klawiszowy działa też w trakcie innego zrzutu
            return
        self.shooting = True
        visible = self.root.state() == "normal"
        self.hide_window()
        self.corner.hide()
        self.root.after(300, self.shoot_hidden, grab, visible)  # czas na zniknięcie okna z ekranu

    def shoot_hidden(self, grab, visible):
        try:
            im = grab()
        except Exception as e:
            self.error(f"Nie udało się zrobić zrzutu: {e}")
            im = None
        finally:
            self.shooting = False
            if visible:
                self.root.deiconify()
        if im:
            self.submit(save_image, im, self.cfg["folder"], self.cfg["image"])

    def grab_full(self):
        return ImageGrab.grab(all_screens=not MAC)

    def grab_region(self):
        if not MAC:
            return self.grab_region_windows()
        with tempfile.TemporaryDirectory() as d:
            png = Path(d) / "s.png"
            subprocess.run(["screencapture", "-i", "-x", png])
            if not png.exists():  # Esc
                return None
            with Image.open(png) as im:
                im.load()
                return im

    def grab_region_windows(self):
        import ctypes
        x, y, w, h = (ctypes.windll.user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        top = tk.Toplevel(self.root, cursor="crosshair")
        top.overrideredirect(True)
        top.geometry(f"{w}x{h}+{x}+{y}")
        top.attributes("-alpha", 0.3, "-topmost", True)
        canvas = tk.Canvas(top, bg="black", highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        rect = canvas.create_rectangle(0, 0, 0, 0, outline="white", fill="gray", width=2)
        start, box = [], []

        def press(e):
            start[:] = [e.x, e.y]

        def drag(e):
            if start:
                canvas.coords(rect, *start, e.x, e.y)

        def release(e):
            if start:
                (x0, x1), (y0, y1) = sorted((start[0], e.x)), sorted((start[1], e.y))
                if x1 > x0 and y1 > y0:
                    box[:] = [x + x0, y + y0, x + x1, y + y1]
                top.destroy()

        canvas.bind("<ButtonPress-1>", press)
        canvas.bind("<B1-Motion>", drag)
        canvas.bind("<ButtonRelease-1>", release)
        top.bind("<Escape>", lambda e: top.destroy())
        top.focus_force()
        self.root.wait_window(top)
        if not box:
            return None
        self.root.after(150, self.root.quit)  # czas na zniknięcie nakładki
        self.root.mainloop()
        return ImageGrab.grab(tuple(box), all_screens=True)

    # --- nagrywanie ---
    def toggle_recording(self):
        if self.rec:
            self.stop_recording()
            return
        if self.shooting:
            return
        try:
            raw = new_path(self.cfg["folder"], ".raw.mkv")
            log = tempfile.TemporaryFile()
            self.rec = (start_recording(raw, log), raw, log)
        except OSError as e:
            self.error(f"Nie udało się zacząć nagrywania: {e}")
            return
        self.rec_button["text"] = "Stop"
        self.status["text"] = "Nagrywam…"
        for b in self.buttons:
            b.state(["disabled"])
        self.hide_window()
        self.corner.hide()
        self.menubar.set_recording(True)

    def stop_recording(self):
        rec, self.rec = self.rec, None
        self.rec_button["text"] = "Nagrywaj"
        for b in self.buttons:
            b.state(["!disabled"])
        self.menubar.set_recording(False)
        self.submit(finish_recording, *rec, self.cfg["video"])

    def close(self):
        if self.rec:
            self.stop_recording()
        self.menubar.close()
        self.root.destroy()


def finish_recording(proc, raw, log, fmt):
    try:
        proc.communicate(b"q")  # "q" domyka plik poprawnie, kill mógłby go uszkodzić
    except OSError:
        proc.wait()
    with log:
        log.seek(0)
        error = log.read().decode(errors="replace")[-500:]
    if not raw.exists() or not raw.stat().st_size:
        raw.unlink(missing_ok=True)
        raise RuntimeError(f"Nagrywanie nie wystartowało (sprawdź uprawnienia do ekranu).\n{error}")
    return convert_video(raw, fmt)


if __name__ == "__main__":
    clicks = queue.Queue()
    if not MAC:
        if not system.single_instance(lambda: clicks.put("settings")):
            sys.exit()
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # bez tego zaznaczenie rozjeżdża się przy skalowaniu
    root = tk.Tk()
    if not MAC and getattr(sys, "frozen", False):
        root.iconbitmap(default=sys.executable)  # logo z pliku .exe zamiast piórka Tk
    App(root, clicks)
    root.mainloop()
