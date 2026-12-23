"""Small window shown on Windows while recording: a blinking red dot, "Recording…" and a stop button. The recording does not show it.

macOS has no such window, because recordings there ignore the request to leave a window out (checked on macOS 26).
"""
import ctypes
import sys
import tkinter as tk

import ui
from editor import arc
from lang import tr

RED = "#e53935"


class Overlay:
    def __init__(self, root, on_stop):
        self.root = root
        self.window = tk.Toplevel(root, bg=ui.BG, padx=ui.px(6), pady=ui.px(6))
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        self.dot = tk.Canvas(self.window, width=ui.px(30), height=ui.px(30), bg=ui.BG, highlightthickness=0, bd=0,
                             cursor="fleur")
        self.dot.grid(row=0, column=0)
        self.text = ui.label(self.window)
        self.text.grid(row=0, column=1, padx=(0, ui.px(12)))
        self.button = ui.Button(self.window, "", on_stop, icon="stop")
        self.button.grid(row=0, column=2)
        self.dot.bind("<ButtonPress-1>", lambda e: self.__dict__.update(grip=(e.x, e.y)))
        self.dot.bind("<B1-Motion>", lambda e: self.window.geometry(
            f"+{e.x_root - self.grip[0] - ui.px(6)}+{e.y_root - self.grip[1] - ui.px(6)}"))
        self.blinking = None
        ui.dress(self.window)

    def show(self):
        if not sys.platform == "win32":
            return
        self.text["text"] = tr("Recording…")
        self.button.text = tr("Stop")
        self.window.update_idletasks()
        user32, handle = ctypes.windll.user32, ctypes.c_void_p(int(self.window.wm_frame(), 16))
        # older Windows 10 would record a black rectangle instead of leaving the window out
        if sys.getwindowsversion().build < 19041 or not user32.SetWindowDisplayAffinity(handle, 0x11):
            return  # 0x11: WDA_EXCLUDEFROMCAPTURE
        # WS_EX_NOACTIVATE: the recorded program keeps the keyboard
        user32.SetWindowLongW(handle, -20, user32.GetWindowLongW(handle, -20) | 0x08000000)
        self.window.geometry(f"+{self.root.winfo_screenwidth() - self.window.winfo_reqwidth() - ui.px(16)}"
                             f"+{self.root.winfo_screenheight() - self.window.winfo_reqheight() - ui.px(64)}")
        self.window.deiconify()
        self.blink(True)

    def blink(self, on):
        center = 15 * ui.U
        ui.paint(self.dot, [("poly", arc(center, center, 6 * ui.U, 0, 360), RED)] if on else [])
        self.blinking = self.root.after(600, self.blink, not on)

    def hide(self):
        if self.blinking:
            self.root.after_cancel(self.blinking)
            self.blinking = None
        self.window.withdraw()
