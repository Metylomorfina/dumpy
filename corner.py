"""Panel in the bottom-left corner of the main screen where files can be dropped."""
import sys
import time

from lang import tr

WIDTH, HEIGHT = 240, 130
ACTIONS = ("Compress", "Extract sound")  # from the bottom, so the corner itself still means compressing

if sys.platform == "darwin":
    import objc
    import Quartz  # noqa: F401, teaches PyObjC the CGColor type
    from AppKit import (
        NSURL, NSBox, NSColor, NSDragOperationCopy, NSDragOperationNone, NSEvent, NSFont, NSMakeRect, NSPanel,
        NSPasteboardTypeFileURL, NSProcessInfo, NSStatusWindowLevel, NSTextAlignmentCenter, NSTextField,
        NSVisualEffectView)

    class DropView(objc.lookUpClass("NSView")):
        def draggingEntered_(self, info):
            self.highlight_(True)
            # unless the source allows copying, the system rejects the drop anyway
            return NSDragOperationCopy if info.draggingSourceOperationMask() & NSDragOperationCopy \
                else NSDragOperationNone

        def draggingExited_(self, info):
            self.highlight_(False)

        def draggingEnded_(self, info):
            self.highlight_(False)

        def highlight_(self, on):
            self.layer().setBackgroundColor_(NSColor.colorWithWhite_alpha_(1, .15 if on else 0).CGColor())

        def performDragOperation_(self, info):
            urls = info.draggingPasteboard().readObjectsForClasses_options_([NSURL], None) or []
            paths = [u.path() for u in urls if u.isFileURL()]
            if paths:
                self.on_drop(paths, self.extract)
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
            glass = NSVisualEffectView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, HEIGHT))
            glass.setMaterial_(13)  # HUD: readable on any background
            glass.setState_(1)  # also when Dumpy is not active
            glass.setWantsLayer_(True)
            glass.layer().setCornerRadius_(16)
            glass.layer().setMaskedCorners_(8)  # only the top right one, the rest touches the screen edges
            glass.layer().setMasksToBounds_(True)  # highlighting follows the rounded corner
            self.label = self._label(NSMakeRect(12, 20, WIDTH - 24, HEIGHT - 50))
            glass.addSubview_(self.label)
            self.zones = []
            for i in range(len(ACTIONS)):
                zone = DropView.alloc().initWithFrame_(NSMakeRect(0, i * HEIGHT / 2, WIDTH, HEIGHT / 2))
                zone.on_drop, zone.extract = on_drop, i == 1
                zone.setWantsLayer_(True)
                zone.registerForDraggedTypes_([NSPasteboardTypeFileURL])
                zone.label = self._label(NSMakeRect(12, HEIGHT / 4 - 12, WIDTH - 24, 22))
                zone.addSubview_(zone.label)
                glass.addSubview_(zone)
                self.zones.append(zone)
            self.line = NSBox.alloc().initWithFrame_(NSMakeRect(16, HEIGHT / 2, WIDTH - 32, 1))
            self.line.setBoxType_(2)  # separator
            glass.addSubview_(self.line)
            self.window.setOpaque_(False)
            self.window.setBackgroundColor_(NSColor.clearColor())
            self.window.setContentView_(glass)

        def _label(self, frame):
            label = NSTextField.wrappingLabelWithString_("")
            label.setFrame_(frame)
            label.setAlignment_(NSTextAlignmentCenter)
            label.setFont_(NSFont.systemFontOfSize_(15))
            label.setSelectable_(False)
            return label

        def mouse(self):
            p = NSEvent.mouseLocation()  # (0, 0) is the bottom-left corner of the main screen
            return p.x, p.y, bool(NSEvent.pressedMouseButtons() & 1)

        def show(self, text):
            """text: a message, or None for the two drop zones."""
            self.label.setStringValue_(text or "")
            self.line.setHidden_(text is not None)
            for zone, action in zip(self.zones, ACTIONS):
                zone.setHidden_(text is not None)
                zone.label.setStringValue_(tr(action))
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
            self.window["bg"] = "#5a5a5a"  # visible as a line between the zones
            style = {"font": ("Segoe UI", 12), "wraplength": WIDTH - 24, "bg": "#1e1e1e", "fg": "#ffffff"}
            self.label = tk.Label(self.window, **style)
            self.zones = []
            for i in range(len(ACTIONS)):
                zone = tk.Label(self.window, **style)
                zone.drop_target_register(DND_FILES)

                def hover(event, zone=zone, color="#404040"):
                    zone["bg"] = color
                    return COPY

                def drop(event, zone=zone, extract=i == 1):
                    zone["bg"] = style["bg"]
                    on_drop(root.tk.splitlist(event.data), extract)
                    return COPY

                zone.dnd_bind("<<DropEnter>>", hover)
                zone.dnd_bind("<<DropLeave>>", lambda e, hover=hover: hover(e, color=style["bg"]))
                zone.dnd_bind("<<Drop>>", drop)
                self.zones.append(zone)

        def mouse(self):
            x, y = self.root.winfo_pointerxy()
            pressed = ctypes.windll.user32.GetAsyncKeyState(1) & 0x8000
            return x, self.root.winfo_screenheight() - 1 - y, bool(pressed)

        def show(self, text):
            """text: a message, or None for the two drop zones."""
            if text is None:
                self.label.place_forget()
                for i, (zone, action) in enumerate(zip(self.zones, ACTIONS)):
                    zone["text"] = tr(action)
                    zone.place(x=0, rely=.5 - i / 2, relwidth=1, relheight=.5, height=-1)
            else:
                self.label["text"] = text
                self.label.place(x=0, y=0, relwidth=1, relheight=1)
                self.label.lift()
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
                self.panel.show(None)
            self.hide_at = now + 0.6  # extra time for the drop to reach the window
        elif self.hide_at is not None:
            if pressed and 0 <= x < WIDTH and 0 <= y < HEIGHT:
                self.hide_at = max(self.hide_at, now + 0.6)
            elif now > self.hide_at:
                self.hide()
