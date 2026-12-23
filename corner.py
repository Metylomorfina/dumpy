"""Panel in the bottom-left corner of the chosen monitor where files can be dropped."""
import sys
import time

import ui
from lang import tr

WIDTH, HEIGHT = 400, 132
ZONES = {  # action: text, column, row from the top; the corner itself means compressing
    "extract": ("Extract sound", 0, 0),
    "trim": ("Trim", 1, 0),
    "compress": ("Compress", 0, 1),
    "clean": ("Remove metadata", 1, 1),
}


def tile(action, hover, u=1):
    """Shapes of a zone. It fills a quarter of the panel, so that there are no gaps between the zones."""
    _, column, row = ZONES[action]
    x, y = (3 if column else 8) * u, (3 if row else 8) * u
    return [ui.box(x, y, x + 189 * u, y + 55 * u, 10 * u, ui.HOVER if hover else ui.PRESSED),
            *ui.icon(action, x + 12 * u, y + 14.5 * u, 26 * u, ui.TEXT)]


if sys.platform == "darwin":
    import objc
    import Quartz  # noqa: F401, teaches PyObjC the CGColor type
    from AppKit import (
        NSURL, NSColor, NSDragOperationCopy, NSDragOperationNone, NSEvent, NSFont, NSMakeRect, NSPanel,
        NSPasteboardTypeFileURL, NSProcessInfo, NSScreen, NSStatusWindowLevel, NSTextAlignmentCenter, NSTextField,
        NSVisualEffectView)

    import editor

    class DropView(objc.lookUpClass("NSView")):
        def isFlipped(self):
            return True

        def drawRect_(self, dirty):
            editor.draw_shapes(self.shapes, dirty)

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
            self.shapes = tile(self.action, on)
            self.setNeedsDisplay_(True)

        def performDragOperation_(self, info):
            urls = info.draggingPasteboard().readObjectsForClasses_options_([NSURL], None) or []
            paths = [u.path() for u in urls if u.isFileURL()]
            if paths:
                self.on_drop(paths, self.action)
            return bool(paths)

    class Panel:
        size = WIDTH, HEIGHT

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
            self.label = self._label(NSMakeRect(0, 0, 0, 0))
            glass.addSubview_(self.label)
            self.zones = []
            width, height = WIDTH / 2, HEIGHT / 2
            for action, (_, column, row) in ZONES.items():
                zone = DropView.alloc().initWithFrame_(NSMakeRect(column * width, (1 - row) * height, width, height))
                zone.on_drop, zone.action = on_drop, action
                zone.highlight_(False)
                zone.registerForDraggedTypes_([NSPasteboardTypeFileURL])
                zone.label = self._label(NSMakeRect((3 if column else 8) + 46, (3 if row else 8) + 17, 140, 20))
                zone.label.setAlignment_(0)
                zone.addSubview_(zone.label)
                glass.addSubview_(zone)
                self.zones.append(zone)
            self.window.setOpaque_(False)
            self.window.setBackgroundColor_(NSColor.clearColor())
            self.window.setContentView_(glass)

        def _label(self, frame):
            label = NSTextField.wrappingLabelWithString_("")
            label.setFrame_(frame)
            label.setAlignment_(NSTextAlignmentCenter)
            label.setFont_(NSFont.systemFontOfSize_(14))
            label.setSelectable_(False)
            return label

        def mouse(self):
            p = NSEvent.mouseLocation()  # (0, 0) is the bottom-left corner of the main screen
            return p.x, p.y, bool(NSEvent.pressedMouseButtons() & 1)

        def monitors(self):
            """(name, left edge, bottom edge, width, height) in the coordinates of mouse(), the main one first."""
            return [(s.localizedName(), *map(int, (*s.frame().origin, *s.frame().size))) for s in NSScreen.screens()]

        def show(self, text, x, bottom):
            """text: a message, or None for the drop zones."""
            self.window.setFrameOrigin_((x, bottom))
            self.label.setStringValue_(text or "")
            height = self.label.cell().cellSizeForBounds_(NSMakeRect(0, 0, WIDTH - 32, HEIGHT)).height
            self.label.setFrame_(NSMakeRect(16, (HEIGHT - height) / 2, WIDTH - 32, height))
            for view in self.zones:
                view.setHidden_(text is not None)
            for zone in self.zones:
                zone.label.setStringValue_(tr(ZONES[zone.action][0]))
            self.window.orderFrontRegardless()

        def hide(self):
            self.window.orderOut_(None)

elif sys.platform.startswith("linux"):
    import system

    class Panel:
        """Wayland restricts global pointer polling and top-most corner panels; safe no-op stub."""
        size = WIDTH, HEIGHT

        def __init__(self, root, on_drop):
            self.root = root
            self.on_drop = on_drop

        def mouse(self):
            return -1, -1, False

        def monitors(self):
            return [(name, x0, self.root.winfo_screenheight() - y1, x1 - x0, y1 - y0)
                    for name, (x0, y0, x1, y1) in system.monitors()]

        def show(self, text, left, bottom):
            pass

        def hide(self):
            pass

else:
    import ctypes
    import tkinter as tk

    from tkinterdnd2 import COPY, DND_FILES, TkinterDnD

    import system

    class Panel:
        def __init__(self, root, on_drop):
            TkinterDnD._require(root)
            self.root = root
            self.window = tk.Toplevel(root)
            self.window.withdraw()
            self.window.overrideredirect(True)
            self.window.attributes("-topmost", True)
            self.size = ui.px(WIDTH), ui.px(HEIGHT)
            self.label = tk.Label(self.window, wraplength=ui.px(WIDTH - 32), font=("Segoe UI", 10), bg=ui.BG, fg=ui.TEXT)
            self.zones = {}
            for action in ZONES:
                zone = tk.Canvas(self.window, bg=ui.BG, highlightthickness=0, bd=0)
                zone.drop_target_register(DND_FILES)

                def hover(event, action=action, on=True):
                    self.draw(action, on)
                    return COPY

                def drop(event, action=action):
                    self.draw(action, False)
                    on_drop(root.tk.splitlist(event.data), action)
                    return COPY

                zone.dnd_bind("<<DropEnter>>", hover)
                zone.dnd_bind("<<DropLeave>>", lambda e, hover=hover: hover(e, on=False))
                zone.dnd_bind("<<Drop>>", drop)
                self.zones[action] = zone
            ui.dress(self.window)

        def draw(self, action, hover):
            title, column, row = ZONES[action]
            ui.paint(self.zones[action], tile(action, hover, ui.U))
            self.zones[action].create_text(ui.px((3 if column else 8) + 46), ui.px((3 if row else 8) + 27.5), text=tr(title),
                                           font=("Segoe UI", 10), fill=ui.TEXT, anchor="w")

        def mouse(self):
            x, y = self.root.winfo_pointerxy()
            pressed = ctypes.windll.user32.GetAsyncKeyState(1) & 0x8000
            return x, self.root.winfo_screenheight() - 1 - y, bool(pressed)

        def monitors(self):
            """(name, left edge, bottom edge, width, height) in the coordinates of mouse(), the main one first."""
            return [(name, x0, self.root.winfo_screenheight() - y1, x1 - x0, y1 - y0)
                    for name, (x0, y0, x1, y1) in system.monitors()]

        def show(self, text, left, bottom):
            """text: a message, or None for the drop zones."""
            if text is None:
                self.label.place_forget()
                width, height = self.size[0] // 2, self.size[1] // 2
                for action, (_, column, row) in ZONES.items():
                    self.zones[action].place(x=column * width, y=row * height, width=width, height=height)
            else:
                self.label["text"] = text
                self.label.place(x=0, y=0, relwidth=1, relheight=1)
                self.label.lift()
            width, height = self.size
            self.window.geometry(f"{width}x{height}+{left}+{self.root.winfo_screenheight() - bottom - height}")
            self.window.deiconify()
            if text is None:
                self.window.update_idletasks()  # the zones need their size
                for action in ZONES:
                    self.draw(action, False)

        def hide(self):
            self.window.withdraw()


class Corner:
    def __init__(self, root, on_drop, monitor):
        self.panel = Panel(root, on_drop)
        self.monitor = monitor  # name
        self.hide_at = None  # None = hidden

    def place(self):
        """(left edge, bottom edge, width of the area that shows the panel) on the chosen monitor, or on the main one
        if that is disconnected."""
        monitors = self.panel.monitors() or [("", 0, 0, 0, 0)]  # none for a moment while displays are switched
        _, left, bottom, *_ = next((m for m in monitors if m[0] == self.monitor), monitors[0])
        # the pointer does not stop at an edge shared with another monitor, so the corner is harder to hit
        shared = any(x <= left - 1 < x + width and y <= bottom < y + height for _, x, y, width, height in monitors)
        return left, bottom, 60 if shared else 10

    def message(self, text):
        self.panel.show(text, *self.place()[:2])
        self.hide_at = time.monotonic() + 4

    def hide(self):
        self.panel.hide()
        self.hide_at = None

    def tick(self):
        """Shows the panel when something is dragged into the corner; hides it after leaving or releasing."""
        x, y, pressed = self.panel.mouse()
        now = time.monotonic()
        if pressed:
            left, bottom, reach = self.place()
            x, y = x - left, y - bottom
        if pressed and 0 <= x < reach and 0 <= y < 10:
            if self.hide_at is None:
                self.panel.show(None, left, bottom)
            self.hide_at = now + 0.6  # extra time for the drop to reach the window
        elif self.hide_at is not None:
            if pressed and 0 <= x < self.panel.size[0] and 0 <= y < self.panel.size[1]:
                self.hide_at = max(self.hide_at, now + 0.6)
            elif now > self.hide_at:
                self.hide()
