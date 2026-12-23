"""Look of the windows: dark controls drawn the same way on both systems, matching the editor's toolbars."""
import sys
import tempfile
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageTk

from editor import arc, rounded, shape_mask

MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
BG, CARD, CONTROL, HOVER, PRESSED = "#1e1e1e", "#282828", "#363636", "#454545", "#2e2e2e"
TEXT, MUTED, DIM, ACCENT = "#f2f2f2", "#a6a6a6", "#6e6e6e", "#ffffff"
ICONS = {  # polylines on a 32×32 grid
    "full": [rounded(7, 8, 25, 20.5, 2.5), (16, 20.5, 16, 24.5), (12, 24.5, 20, 24.5)],
    "region": [(8.5, 13, 8.5, 8.5, 13, 8.5), (19, 8.5, 23.5, 8.5, 23.5, 13), (23.5, 19, 23.5, 23.5, 19, 23.5),
               (13, 23.5, 8.5, 23.5, 8.5, 19)],
    "record": [arc(16, 16, 8.5, 0, 360), arc(16, 16, 2.5, 0, 360), arc(16, 16, 1, 0, 360)],
    "stop": [rounded(10, 10, 22, 22, 2.5)],
    "record_sound": [rounded(12.8, 7, 19.2, 18.5, 3.2), arc(16, 15.5, 6.8, 0, 180), (16, 22.3, 16, 25.5)],
    "compress": [(8.5, 8.5, 14, 14), (14, 9.5, 14, 14, 9.5, 14), (23.5, 23.5, 18, 18), (18, 22.5, 18, 18, 22.5, 18)],
    "extract": [(8, 14.5, 8, 17.5), (12, 11, 12, 21), (16, 8, 16, 24), (20, 12, 20, 20), (24, 14.5, 24, 17.5)],
    "trim": [arc(11, 11, 2.6, 0, 360), arc(11, 21, 2.6, 0, 360), (13.2, 12.6, 24, 20.5), (13.2, 19.4, 24, 11.5)],
    "clean": [(*arc(16, 13.5, 6, 155, 385), 16, 25, *arc(16, 13.5, 6, 155, 156)[:2]), (13.8, 11.3, 18.2, 15.7),
              (18.2, 11.3, 13.8, 15.7)],
    "open": [(9, 13, 16, 20, 23, 13)],
}
U = 1  # pixels per unit; more than 1 on scaled Windows displays


def _linux_scale(root):
    import re
    import shutil
    import subprocess
    if shutil.which("xrdb"):
        out = subprocess.run(["xrdb", "-query"], capture_output=True, text=True, errors="replace").stdout
        m = re.search(r"Xft\.dpi:\s*([\d.]+)", out)
        if m:
            return max(1.0, float(m[1]) / 96.0)
    return max(1.0, root.winfo_fpixels("1i") / 96.0)


def setup(root):
    global U
    if MAC:
        U = 1
    elif LINUX:
        U = _linux_scale(root)  # Xft already scales Tk fonts; match widget geometry to the same DPI
    else:
        U = max(1, root.winfo_fpixels("1i") / 96)
    root["bg"] = BG
    if MAC:  # the title bar and menus
        from AppKit import NSAppearance, NSApplication
        NSApplication.sharedApplication().setAppearance_(NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua"))


def px(value):
    return round(value * U)


def font(bold=False):
    f = tkfont.nametofont("TkDefaultFont").copy()
    if bold:
        f.configure(weight="bold")
    return f


def dress(window):
    """Dark title bar on Windows; for a window without one, rounded corners (Windows 11)."""
    if MAC or LINUX:
        return
    import ctypes
    window.update_idletasks()
    attribute = (33, 2) if window.overrideredirect() else (20, 1)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(int(window.wm_frame(), 16)), attribute[0], ctypes.byref(ctypes.c_int(attribute[1])), 4)


def center(window):
    window.update_idletasks()
    window.geometry(f"+{(window.winfo_screenwidth() - window.winfo_reqwidth()) // 2}"
                    f"+{max(0, window.winfo_screenheight() - window.winfo_reqheight()) // 3}")


def icon(name, x, y, size, color):
    """Shapes of an icon with the top-left corner at (x, y)."""
    k = size / 32
    return [("line", tuple(v * k + (y if i % 2 else x) for i, v in enumerate(line)), color, 2 * k, 1)
            for line in ICONS[name]]


def box(x0, y0, x1, y1, r, color):
    return "poly", rounded(x0, y0, x1, y1, r), color


def paint(canvas, shapes):
    """Replaces the canvas content with smooth shapes; Tk's own ones have jagged edges or rounded coordinates."""
    k = 2 if MAC else 1  # Retina
    width, height = canvas.winfo_width(), canvas.winfo_height()
    size = width * k, height * k
    im = Image.new("RGB", size, canvas["bg"])
    for shape in shapes:
        im.paste(shape[2], (0, 0), shape_mask(shape, k, (0, 0, *size)))
    canvas.delete("all")
    if MAC:  # an ordinary Tk image would be blurry
        with tempfile.NamedTemporaryFile(suffix=".png") as file:
            im.save(file.name, compress_level=1)
            picture = canvas.tk.call("image", "create", "nsimage", "-source", file.name, "-as", "file",
                                     "-width", width, "-height", height)
        if hasattr(canvas, "picture"):
            canvas.tk.call("image", "delete", canvas.picture)
    else:
        picture = ImageTk.PhotoImage(im, master=canvas)
    canvas.picture = picture  # Tk loses an image without a reference
    canvas.create_image(0, 0, image=picture, anchor="nw")


def label(parent, text="", color=TEXT, bold=False, **options):
    f = font(bold)
    widget = tk.Label(parent, text=text, font=f, fg=color, bg=parent["bg"], justify="left", bd=0, padx=0, pady=0, **options)
    widget.font = f  # Tk loses a font without a reference
    return widget


def frame(parent, bg=None, **options):
    return tk.Frame(parent, bg=bg or parent["bg"], **options)


def tab_bar(parent):
    bar = frame(parent, CARD, padx=px(3), pady=px(3))
    back = tk.Canvas(bar, bg=parent["bg"], highlightthickness=0, bd=0)
    back.place(x=-px(3), y=-px(3), relwidth=1, relheight=1, width=px(6), height=px(6))
    back.bind("<Configure>", lambda e: paint(back, [box(0, 0, e.width - 1, e.height - 1, 10 * U, CARD)]))
    return bar


class Button(tk.Canvas):
    """Reacts to the mouse, Tab and Space; other controls change only the drawing."""
    height, pad = 30, 14

    def __init__(self, parent, text="", command=None, icon=None, primary=False, width=None):
        self.font = font()
        self._text, self.icon, self.primary, self.command = text, icon, primary, command
        self.hover = self.pressed = self.focused = self.disabled = False
        self.fixed = width
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, bd=0, takefocus=1, height=px(self.height),
                         width=self.needed())
        for event, changes in (("<Enter>", {"hover": True}), ("<Leave>", {"hover": False, "pressed": False}),
                               ("<ButtonPress-1>", {"pressed": True}), ("<FocusIn>", {"focused": True}),
                               ("<FocusOut>", {"focused": False}), ("<Configure>", {})):
            self.bind(event, lambda e, changes=changes: self.change(**changes))
        self.bind("<ButtonRelease-1>", self.release)
        for key in ("<space>", "<Return>"):
            self.bind(key, lambda e: self.invoke())

    def needed(self):
        return px(self.fixed) if self.fixed else \
            self.font.measure(self._text) + px(2 * self.pad + (24 if self.icon else 0))

    def change(self, **changes):
        self.__dict__.update(changes)
        self.draw()

    def release(self, _):
        if self.pressed:
            self.change(pressed=False)
            self.invoke()

    def invoke(self):
        if not self.disabled and self.command:
            self.command()
        return "break"

    @property
    def text(self):
        return self._text

    @text.setter
    def text(self, value):
        self._text = value
        self.configure(width=self.needed())
        self.draw()

    def state(self, names):
        """As in ttk: ["disabled"] or ["!disabled"]."""
        self.change(disabled="disabled" in names)

    def fill(self):
        if self.primary and not self.disabled:
            return "#d0d0d0" if self.pressed or self.hover else ACCENT
        return CONTROL if self.disabled else PRESSED if self.pressed else HOVER if self.hover else CONTROL

    def color(self):
        return DIM if self.disabled else BG if self.primary else TEXT

    def outline(self, r):
        """The focus ring and the background."""
        w, h, line = self.winfo_width(), self.winfo_height(), 2 * U
        ring = [box(0, 0, w - 1, h - 1, r, ACCENT), box(line / 2, line / 2, w - 1 - line / 2, h - 1 - line / 2, r - 1, BG)] \
            if self.focused else []
        inset = line if self.focused else 0
        return [*ring, box(inset, inset, w - 1 - inset, h - 1 - inset, r, self.fill())]

    def draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2:  # not on the screen yet, <Configure> will come
            return
        size, text_width = px(20), self.font.measure(self._text)
        left = (w - text_width - (size + px(4) if self.icon else 0)) / 2
        paint(self, [*self.outline(7 * U), *(icon(self.icon, left, (h - size) / 2, size, self.color()) if self.icon else [])])
        self.create_text(left + (size + px(4) if self.icon else 0), h / 2, text=self._text, font=self.font,
                         fill=self.color(), anchor="w")


class Tile(Button):
    """An icon above the text."""
    height = 68

    def draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2:
            return
        size = px(28)
        paint(self, [*self.outline(10 * U), *icon(self.icon, (w - size) / 2, 10 * U, size, self.color())])
        self.create_text(w / 2, h - 18 * U, text=self._text, font=self.font, fill=self.color())


class Chosen(Button):
    """One of several options; variable holds the chosen value."""

    def __init__(self, parent, text, variable, value, command=None, **options):
        self.variable, self.value, self.after_choice = variable, value, command
        super().__init__(parent, text, self.choose, **options)
        trace = variable.trace_add("write", lambda *_: self.draw())
        self.bind("<Destroy>", lambda e: variable.trace_remove("write", trace))

    def choose(self):
        self.variable.set(self.value)
        if self.after_choice:
            self.after_choice()

    def chosen(self):
        return self.variable.get() == self.value


class Tab(Chosen):
    height = 28

    def fill(self):
        return HOVER if self.chosen() else CONTROL if self.hover else self["bg"]

    def color(self):
        return DIM if self.disabled else TEXT if self.chosen() or self.hover else MUTED


class Choice(Chosen):
    """A row with a dot and columns; columns: (x, text)."""
    height = 32

    def __init__(self, parent, columns, *args):
        self.columns = columns
        super().__init__(parent, "", *args, width=1)

    def fill(self):
        return CONTROL if self.chosen() else PRESSED if self.hover else self["bg"]

    def draw(self):
        if self.winfo_width() < 2:
            return
        y, r = self.winfo_height() / 2, 7 * U
        dot = [("line", arc(px(18), y, r, 0, 360), ACCENT if self.chosen() else DIM, 1.5 * U, 1)]
        if self.chosen():
            dot.append(("poly", arc(px(18), y, r - 3 * U, 0, 360), ACCENT))
        paint(self, [*self.outline(8 * U), *dot])
        for i, (x, text) in enumerate(self.columns):
            self.create_text(px(x), y, text=text, font=self.font, anchor="w", fill=TEXT if i == 0 else MUTED)


class Switch(Chosen):
    """On or off; variable is a BooleanVar."""
    height = 26

    def __init__(self, parent, text, variable, command):
        super().__init__(parent, text, variable, True, command)

    def needed(self):
        return self.font.measure(self._text) + px(46) if self._text else px(38)

    def choose(self):
        self.variable.set(not self.variable.get())
        self.after_choice()

    def draw(self):
        if self.winfo_width() < 2:
            return
        y, on = self.winfo_height() / 2, self.chosen()
        x = px(27 if on else 11)
        ring = [box(0, y - 11 * U, px(38), y + 11 * U, 11 * U, ACCENT), box(U, y - 10 * U, px(38) - U, y + 10 * U, 10 * U, BG)] \
            if self.focused else []
        track = PRESSED if self.disabled else ACCENT if on else HOVER if self.hover else CONTROL
        paint(self, [*ring, box(px(2), y - 9 * U, px(36), y + 9 * U, 9 * U, track),
                     ("poly", arc(x, y, 6 * U, 0, 360), DIM if self.disabled else BG if on else MUTED)])
        self.create_text(px(46), y, text=self._text, font=self.font, anchor="w", fill=DIM if self.disabled else TEXT)


class Menu(Button):
    """A button with a list; items() gives [(text, command)] when the list opens."""

    def __init__(self, parent, items, width):
        self.items = items
        super().__init__(parent, command=self.open, width=width)

    def open(self):
        menu = tk.Menu(self, tearoff=False, bg=CONTROL, fg=TEXT, activebackground=HOVER, activeforeground=TEXT, bd=0,
                       activeborderwidth=0)
        for item in self.items():
            if item is None:
                menu.add_separator()
            elif item[1] is None:
                menu.add_command(label=item[0], state="disabled")
            else:
                menu.add_command(label=item[0], command=item[1])
        menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())

    def draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2:
            return
        size = px(20)
        paint(self, [*self.outline(7 * U), *icon("open", w - size - px(8), (h - size) / 2, size, MUTED)])
        max_w = max(0, w - size - px(24))
        text = self._text
        if text and self.font.measure(text) > max_w:
            while len(text) > 1 and self.font.measure(text + "…") > max_w:
                text = text[:-1]
            text = text.rstrip() + "…"
        self.create_text(px(12), h / 2, text=text, font=self.font, fill=self.color(), anchor="w")


class Progress(tk.Canvas):
    """Horizontal progress bar; value is in 0..1."""

    def __init__(self, parent, height=10):
        self._value = 0.0
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, bd=0, height=px(height), width=1)
        self.bind("<Configure>", lambda e: self.draw())

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, fraction):
        self._value = max(0.0, min(1.0, float(fraction)))
        self.draw()

    def draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2:
            return
        r = h / 2
        shapes = [box(0, 0, w - 1, h - 1, r, CONTROL)]
        fill_w = round((w - 1) * self._value)
        if fill_w >= 2:
            shapes.append(box(0, 0, max(fill_w, min(w - 1, round(h))), h - 1, r, ACCENT))
        paint(self, shapes)
