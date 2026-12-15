"""Panel in the bottom-left corner of the main screen where files can be dropped."""
import sys
import time

from lang import tr

WIDTH, HEIGHT = 240, 130
HINT = "Drop here\nto compress"

if sys.platform == "darwin":
    import objc
    from AppKit import (
        NSURL, NSColor, NSDragOperationCopy, NSDragOperationNone, NSEvent, NSFont, NSMakeRect, NSPanel,
        NSPasteboardTypeFileURL, NSProcessInfo, NSStatusWindowLevel, NSTextAlignmentCenter, NSTextField,
        NSVisualEffectView)

    class DropView(objc.lookUpClass("NSView")):
        def draggingEntered_(self, info):
            # unless the source allows copying, the system rejects the drop anyway
            return NSDragOperationCopy if info.draggingSourceOperationMask() & NSDragOperationCopy \
                else NSDragOperationNone

        def performDragOperation_(self, info):
            urls = info.draggingPasteboard().readObjectsForClasses_options_([NSURL], None) or []
            paths = [u.path() for u in urls if u.isFileURL()]
            if paths:
                self.on_drop(paths)
            return bool(paths)

    class Panel:
        def __init__(self, root, on_drop):
            # App Nap would pause mouse polling while the main window is minimized
            self.activity = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
                0x00FFFFFF & ~(1 << 20), "drop corner")  # NSActivityUserInitiatedAllowingIdleSystemSleep
            # 1 << 7: the panel does not take focus from Finder
            self.window = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(0, 0, WIDTH, HEIGHT), 1 << 7, 2, False)
            self.window.setLevel_(NSStatusWindowLevel)
            self.window.setHidesOnDeactivate_(False)
            self.window.setReleasedWhenClosed_(False)
            self.window.setCollectionBehavior_(1 | 1 << 8)  # all desktops, also full screen
            view = DropView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, HEIGHT))
            view.on_drop = on_drop
            view.registerForDraggedTypes_([NSPasteboardTypeFileURL])
            self.label = NSTextField.wrappingLabelWithString_("")
            self.label.setFrame_(NSMakeRect(12, 20, WIDTH - 24, HEIGHT - 50))
            self.label.setAlignment_(NSTextAlignmentCenter)
            self.label.setFont_(NSFont.systemFontOfSize_(15))
            self.label.setSelectable_(False)
            glass = NSVisualEffectView.alloc().initWithFrame_(view.frame())
            glass.setMaterial_(13)  # HUD: readable on any background
            glass.setState_(1)  # also when Dumpy is not active
            glass.setWantsLayer_(True)
            glass.layer().setCornerRadius_(16)
            glass.layer().setMaskedCorners_(8)  # only the top right one, the rest touches the screen edges
            glass.addSubview_(self.label)
            view.addSubview_(glass)
            self.window.setOpaque_(False)
            self.window.setBackgroundColor_(NSColor.clearColor())
            self.window.setContentView_(view)

        def mouse(self):
            p = NSEvent.mouseLocation()  # (0, 0) is the bottom-left corner of the main screen
            return p.x, p.y, bool(NSEvent.pressedMouseButtons() & 1)

        def show(self, text):
            self.label.setStringValue_(text)
            self.window.orderFrontRegardless()

        def hide(self):
            self.window.orderOut_(None)

else:
    import ctypes
    import tkinter as tk

    from tkinterdnd2 import COPY, DND_FILES, TkinterDnD

    class Panel:
        def __init__(self, root, on_drop):
            TkinterDnD._require(root)
            self.root = root
            self.window = tk.Toplevel(root)
            self.window.withdraw()
            self.window.overrideredirect(True)
            self.window.attributes("-topmost", True)
            self.label = tk.Label(self.window, font=("Segoe UI", 12), wraplength=WIDTH - 24,
                                  bg="#1e1e1e", fg="#ffffff")
            self.label.pack(fill="both", expand=True)
            self.label.drop_target_register(DND_FILES)

            def drop(event):
                on_drop(root.tk.splitlist(event.data))
                return COPY

            self.label.dnd_bind("<<Drop>>", drop)

        def mouse(self):
            x, y = self.root.winfo_pointerxy()
            pressed = ctypes.windll.user32.GetAsyncKeyState(1) & 0x8000
            return x, self.root.winfo_screenheight() - 1 - y, bool(pressed)

        def show(self, text):
            self.label["text"] = text
            self.window.geometry(f"{WIDTH}x{HEIGHT}+0+{self.root.winfo_screenheight() - HEIGHT}")
            self.window.deiconify()

        def hide(self):
            self.window.withdraw()


class Corner:
    def __init__(self, root, on_drop):
        self.panel = Panel(root, on_drop)
        self.hide_at = None  # None = hidden

    def message(self, text):
        self.panel.show(text)
        self.hide_at = time.monotonic() + 4

    def hide(self):
        self.panel.hide()
        self.hide_at = None

    def tick(self):
        """Shows the panel when something is dragged into the corner; hides it after leaving or releasing."""
        x, y, pressed = self.panel.mouse()
        now = time.monotonic()
        if pressed and 0 <= x < 10 and 0 <= y < 10:
            if self.hide_at is None:
                self.panel.show(tr(HINT))
            self.hide_at = now + 0.6  # extra time for the drop to reach the window
        elif self.hide_at is not None:
            if pressed and 0 <= x < WIDTH and 0 <= y < HEIGHT:
                self.hide_at = max(self.hide_at, now + 0.6)
            elif now > self.hide_at:
                self.hide()
