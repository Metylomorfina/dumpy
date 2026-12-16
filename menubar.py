"""Icon with a menu in the macOS menu bar."""
from AppKit import (
    NSApp, NSBezierPath, NSColor, NSEvent, NSImage, NSMakeRect, NSMenu, NSMenuItem, NSObject, NSPointInRect,
    NSScreen, NSStatusBar, NSVariableStatusItemLength)

from lang import tr


def draw_logo(rect):
    """Simplified logo: a picture in a corner. The system picks the color (template icon)."""
    NSColor.blackColor().set()
    tray = NSBezierPath.bezierPath()
    tray.setLineWidth_(2)
    tray.setLineCapStyle_(1)
    tray.setLineJoinStyle_(1)
    tray.moveToPoint_((2.5, 13))
    tray.lineToPoint_((2.5, 2.5))
    tray.lineToPoint_((13, 2.5))
    tray.stroke()
    tile = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(5.5, 5.5, 11, 11), 2, 2)
    tile.appendBezierPathWithOvalInRect_(NSMakeRect(11.5, 11.5, 2.5, 2.5))
    tile.moveToPoint_((7, 7.5))
    for point in ((10, 11), (12, 9), (13, 10), (15, 7.5)):
        tile.lineToPoint_(point)
    tile.closePath()
    tile.setWindingRule_(1)  # sun and mountains as cutouts
    tile.fill()
    return True


class Target(NSObject):
    def run_(self, item):
        self.on_click(item.representedObject())


class MenuBar:
    def __init__(self, on_click, items):
        """items: (key, title), or None for a separator; on_click gets the key."""
        NSApp.setActivationPolicy_(1)  # accessory: no Dock icon
        self.target = Target.alloc().init()
        self.target.on_click = on_click
        self.items = {}
        menu = NSMenu.alloc().init()
        for entry in items:
            if entry is None:
                menu.addItem_(NSMenuItem.separatorItem())
                continue
            key, title = entry
            item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "run:", "")
            item.setTarget_(self.target)
            item.setRepresentedObject_(key)
            menu.addItem_(item)
            self.items[key] = item
        menu.setAutoenablesItems_(False)
        self.logo = NSImage.imageWithSize_flipped_drawingHandler_((18, 18), False, draw_logo)
        self.logo.setTemplate_(True)
        self.stop = NSImage.imageWithSystemSymbolName_accessibilityDescription_("stop.circle.fill", tr("Recording"))
        self.status = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        self.status.button().setToolTip_("Dumpy")
        self.status.setMenu_(menu)
        self.set_recording(False)

    def set_recording(self, on):
        self.status.button().setImage_(self.stop if on else self.logo)
        self.items["record"].setTitle_(tr("Stop recording") if on else tr("Record screen"))
        for key in ("full", "region", "record_sound", "full_lossless", "region_lossless", "record_lossless"):
            self.items[key].setEnabled_(not on)

    def set_title(self, key, title):
        self.items[key].setTitle_(title)

    def set_hotkeys(self, combos):
        masks = {"Shift": 1 << 17, "Ctrl": 1 << 18, "Option": 1 << 19, "Cmd": 1 << 20}
        for action, combo in combos.items():
            *modifiers, key = combo.split("+")
            self.items[action].setKeyEquivalent_(
                key.lower() if len(key) == 1 else chr(0xF703 + int(key[1:])))  # 0xF704 = NSF1FunctionKey
            self.items[action].setKeyEquivalentModifierMask_(sum(masks[m] for m in modifiers))

    def close(self):
        NSStatusBar.systemStatusBar().removeStatusItem_(self.status)


def activate():
    """Without a Dock icon windows would open underneath other apps."""
    NSApp.activateIgnoringOtherApps_(True)


def mouse_screen(main=False):
    """(x, y, width, height) of the screen with the mouse, or of the main one, from the top-left corner of the main screen."""
    screens = NSScreen.screens()
    mouse = NSEvent.mouseLocation()
    f = next((s for s in screens if NSPointInRect(mouse, s.frame()) and not main), screens[0]).frame()
    top = screens[0].frame().size.height - f.origin.y - f.size.height
    return tuple(int(v) for v in (f.origin.x, top, f.size.width, f.size.height))
