"""Area screenshot overlay: selecting, drawing, copying and saving.

Editor describes the screen as a list of simple shapes (line, polygon, text). The same list is drawn by the overlay
(a native view on macOS, because Tk cannot show images at Retina resolution) and by render() on the final screenshot.
"""
import math
import sys
import tkinter as tk
from functools import lru_cache
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFont, ImageTk

from lang import tr

MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
TOOLS = {"pen": "Pen", "line": "Line", "arrow": "Arrow", "rect": "Rectangle", "marker": "Highlighter",
         "hide": "Hide", "text": "Text"}
MOD = "Cmd" if MAC else "Ctrl"
HINTS = TOOLS | {"color": "Color", "undo": "Undo ({}+Z)", "copy": "Copy ({}+C)",
                 "save": "Save ({}+S or Enter)", "cancel": "Close (Esc)", "record": "Record (Enter)"}
SIDE = [*TOOLS, "color", "undo"]
BOTTOM = ["copy", "save", "cancel"]
RECORD = ["record", "cancel"]  # choosing an area to record
PANEL, HOVER, TEXT = "#1e1e1e", "#404040", "#ffffff"
B, PAD, GAP = 32, 5, 10  # button, panel padding, gap from the selection
COLORS = ["#e53935", "#fb8c00", "#fdd835", "#43a047", "#1e88e5", "#8e24aa", "#000000", "#ffffff"]
COMMANDS = {"z": "undo", "c": "copy", "s": "save", "a": "all", "x": "cancel"}


def arc(x, y, r, start, end):
    """Points of an arc; angles in degrees, clockwise from three o'clock."""
    steps = max(2, round(abs(end - start) / 15))
    return tuple(v for i in range(steps + 1) for a in [math.radians(start + (end - start) * i / steps)]
                 for v in (x + r * math.cos(a), y + r * math.sin(a)))


def rounded(x0, y0, x1, y1, r):
    return (*arc(x0 + r, y0 + r, r, 180, 270), *arc(x1 - r, y0 + r, r, 270, 360),
            *arc(x1 - r, y1 - r, r, 0, 90), *arc(x0 + r, y1 - r, r, 90, 180), x0, y0 + r)


ICONS = {  # polylines on a 32×32 grid
    "pen": [(9.5, 22.5, 10.7, 18, 19.5, 9.2, 22.8, 12.5, 14, 21.3, 9.5, 22.5), (17.3, 11.4, 20.6, 14.7)],
    "line": [(10, 22, 22, 10)],
    "arrow": [(10, 22, 22, 10), (14.5, 10, 22, 10, 22, 17.5)],
    "rect": [rounded(9, 10.5, 23, 21.5, 2)],
    "marker": [(12.5, 16.5, 19.3, 8.8, 23.7, 12.7, 16.9, 20.4, 12.5, 16.5), (12.5, 16.5, 11.5, 20, 13.3, 21.5, 16.9, 20.4),
               (9, 24, 23, 24)],
    "hide": [(9.5, 9.5, 22.5, 9.5, 22.5, 22.5, 9.5, 22.5, 9.5, 9.5), (9.5, 13.8, 22.5, 13.8), (9.5, 18.2, 22.5, 18.2),
             (13.8, 9.5, 13.8, 22.5), (18.2, 9.5, 18.2, 22.5)],
    "text": [(10.5, 12.5, 10.5, 10, 21.5, 10, 21.5, 12.5), (16, 10, 16, 22.5)],
    "undo": [(12.5, 9, 9, 12.5, 12.5, 16), (9, 12.5, *arc(18.5, 17, 4.5, -90, 90), 13, 21.5)],
    "copy": [rounded(12.5, 12.5, 23, 23, 2), (19.5, 9.5, 19, 9, *arc(11, 11, 2, 270, 180), 9, 19, 9.5, 19.5)],
    "save": [(16, 8.5, 16, 18.5), (12, 14.8, 16, 18.8, 20, 14.8), (9, 19.5, 9, 23, 23, 23, 23, 19.5)],
    "cancel": [(11, 11, 21, 21), (11, 21, 21, 11)],
    "record": [arc(16, 16, 7.5, 0, 360), arc(16, 16, 2.5, 0, 360), arc(16, 16, 1, 0, 360)],
}


# --- shapes: ("line", points, color, width, opacity), ("poly", points, color), ("block", (x0, y0, x1, y1), color),
# ("text", (x, y), color, size, text) typed by the user, ("ui", ...) the same but in the system font
def shapes(tool, color, points, text, u):
    (x0, y0), (x1, y1) = points[0], points[-1]
    if tool == "text":
        return [("text", (x0, y0), color, 20 * u, text)]
    if tool == "rect":
        return [("line", (x0, y0, x1, y0, x1, y1, x0, y1, x0, y0), color, 3 * u, 1)]
    if tool == "arrow":
        length = math.hypot(x1 - x0, y1 - y0)
        if not length:
            return []
        head = min(16 * u, length)
        dx, dy = (x1 - x0) / length * head, (y1 - y0) / length * head
        bx, by = x1 - dx, y1 - dy
        return [("line", (x0, y0, bx, by), color, 3 * u, 1),
                ("poly", (x1, y1, bx - dy * .45, by + dx * .45, bx + dy * .45, by - dx * .45), color)]
    flat = tuple(v for p in points for v in p)
    return [("line", flat, color, 16 * u, .4) if tool == "marker" else ("line", flat, color, 3 * u, 1)]


def mosaic(im, k, points, u):
    """Blocks that cover part of the image so that it cannot be read back: few, large and with rounded colors."""
    (ax, ay), (bx, by) = points[0], points[-1]
    x0, y0 = math.floor(min(ax, bx) * k), math.floor(min(ay, by) * k)
    x1, y1 = max(math.ceil(max(ax, bx) * k), x0 + 1), max(math.ceil(max(ay, by) * k), y0 + 1)
    side = max(16 * u * k, (x1 - x0) / 30, (y1 - y0) / 30)
    nx, ny = math.ceil((x1 - x0) / side), math.ceil((y1 - y0) / side)
    xs = [x0 + round((x1 - x0) * i / nx) for i in range(nx + 1)]
    ys = [y0 + round((y1 - y0) * i / ny) for i in range(ny + 1)]
    small = im.crop((x0, y0, x1, y1)).convert("RGB").resize((nx, ny), Image.Resampling.BOX)
    return [("block", (xs[i] / k, ys[j] / k, xs[i + 1] / k, ys[j + 1] / k),
             "#%02x%02x%02x" % tuple(v // 32 * 32 + 16 for v in small.getpixel((i, j))))
            for j in range(ny) for i in range(nx) if xs[i] < xs[i + 1] and ys[j] < ys[j + 1]]


def bounds(shape):
    kind, points, _, *rest = shape
    if kind in ("text", "ui"):
        size, lines = rest[0], rest[1].split("\n")
        return (points[0] - 2, points[1] - 2, points[0] + size * (max(map(len, lines)) + 1),
                points[1] + size * 1.3 * len(lines) + 2)
    pad = (rest[0] / 2 if rest else 0) + 2
    return min(points[::2]) - pad, min(points[1::2]) - pad, max(points[::2]) + pad, max(points[1::2]) + pad


def shape_mask(shape, k, box):
    """Anti-aliased mask of a shape within box (pixels)."""
    kind, points, _, *rest = shape
    n = 4  # supersampling
    x0, y0, x1, y1 = box
    mask = Image.new("L", ((x1 - x0) * n, (y1 - y0) * n))
    d = ImageDraw.Draw(mask)
    xy = [((x * k - x0) * n, (y * k - y0) * n) for x, y in zip(points[::2], points[1::2])]
    if kind == "poly":
        d.polygon(xy, fill=255)
        return mask.reduce(n)
    width, alpha = rest
    d.line(xy, fill=255, width=round(width * k * n))
    r = width * k * n / 2
    for x, y in xy:  # round caps and joins
        d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    return mask.reduce(n).point(lambda v: round(v * alpha))


def render(im, shape_list, k, box):
    """Crops box (overlay coordinates, k pixels per unit) and paints the shapes; other pixels stay unchanged."""
    left, top, right, bottom = (round(v * k) for v in box)
    out = im.crop((left, top, right, bottom)).convert("RGB")
    for shape in shape_list:
        kind, points, color, *rest = shape
        if kind == "text":
            size, text = rest
            try:
                font = ImageFont.truetype("Arial.ttf", round(size * k))
            except OSError:
                font = ImageFont.load_default(round(size * k))
            d = ImageDraw.Draw(out)
            for i, line in enumerate(text.split("\n")):
                d.text((points[0] * k - left, points[1] * k - top + i * sum(font.getmetrics())), line,
                       fill=color, font=font)
            continue
        if kind == "block":
            x0, y0, x1, y1 = (round(v * k) for v in points)
            out.paste(color, (x0 - left, y0 - top, x1 - left, y1 - top))
            continue
        x0, y0, x1, y1 = bounds(shape)
        part = (max(left, math.floor(x0 * k)), max(top, math.floor(y0 * k)),
                min(right, math.ceil(x1 * k)), min(bottom, math.ceil(y1 * k)))
        if part[0] < part[2] and part[1] < part[3]:
            out.paste(color, (part[0] - left, part[1] - top, part[2] - left, part[3] - top),
                      shape_mask(shape, k, part))
    return out


def place_bars(box, screen, side, bottom, gap):
    """Top-left corners of the side and bottom panels: next to the selection, on screen, never overlapping.

    side, bottom: (width, height) of the panels.
    """
    _, _, x1, y1 = box
    sx0, sy0, sx1, sy1 = screen
    side_x = min(max(x1 + gap, sx0 + bottom[0] + 2 * gap), sx1 - side[0] - gap)
    side_y = max(min(y1, sy1 - gap) - side[1], sy0 + gap)
    bottom_x = max(min(x1, side_x - gap) - bottom[0], sx0 + gap)
    bottom_y = max(min(y1 + gap, sy1 - bottom[1] - gap), sy0 + gap)
    return (side_x, side_y), (bottom_x, bottom_y)


class Editor:
    def __init__(self, surface, size, screens, u, on_done, record=False):
        self.surface, self.size, self.screens, self.u, self.on_done = surface, size, screens, u, on_done
        self.record = record  # only an area, without drawing
        self.bottom = RECORD if record else BOTTOM
        self.raw = None  # the selection can be inverted while dragging, box() puts it in order
        self.tool, self.color = None, COLORS[0]
        self.items = []  # [tool, color, points, text]
        self.typing = self.dragging = self.hover = None
        self.palette = False
        self.refresh()

    def box(self):
        if self.raw:
            x0, y0, x1, y1 = self.raw
            return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
        return None

    def annotations(self):
        return [s for item in self.items for s in (
            mosaic(self.surface.im, self.surface.scale, item[2], self.u) if item[0] == "hide"
            else shapes(*item, self.u))]

    # --- appearance ---
    def layout(self):
        """(panel rectangles, {name: top-left corner of the button}); empty without a selection and while dragging."""
        if not self.raw or self.dragging:
            return [], {}
        b, pad, gap, box = B * self.u, PAD * self.u, GAP * self.u, self.box()

        def overlap(s):
            return (max(0, min(s[2], box[2]) - max(s[0], box[0]))
                    * max(0, min(s[3], box[3]) - max(s[1], box[1])))

        thin = b + 2 * pad
        side, bottom = (thin, len(SIDE) * b + 4 * pad), (len(self.bottom) * b + 2 * pad, thin)
        (sx, sy), (bx, by) = place_bars(box, max(self.screens, key=overlap), side, bottom, gap)
        panels = [(bx, by, bx + bottom[0], by + bottom[1])]
        found = {name: (bx + pad + i * b, by + pad) for i, name in enumerate(self.bottom)}
        if self.record:
            return panels, found
        panels.append((sx, sy, sx + side[0], sy + side[1]))
        # color and undo are separated from the tools
        found |= {name: (sx + pad, sy + pad + i * b + (2 * pad if i >= len(TOOLS) else 0))
                  for i, name in enumerate(SIDE)}
        if self.palette:
            width, y = len(COLORS) * b + 2 * pad, found["color"][1]
            x = sx - gap - width if sx - gap - width >= 0 else sx + thin + gap
            panels.append((x, y - pad, x + width, y + b + pad))
            found |= {c: (x + pad + i * b, y) for i, c in enumerate(COLORS)}
        return panels, found

    def buttons(self):
        return self.layout()[1]

    def panel(self, x0, y0, x1, y1, r=10):
        u = self.u
        out = [("line", rounded(x0, y0 + 3 * u, x1, y1 + 3 * u, r * u), "#000000", w * u, .035) for w in range(16, 0, -2)]
        edge = rounded(x0, y0, x1, y1, r * u)
        return [*out, ("poly", edge, PANEL), ("line", edge, "#ffffff", u, .16)]

    def button(self, name, x, y):
        u, active = self.u, name == self.tool
        ink = PANEL if active else TEXT
        out = []
        if active or name == self.hover:
            out.append(("poly", rounded(x + u, y + u, x + 31 * u, y + 31 * u, 7 * u), TEXT if active else HOVER))
        if name in COLORS or name == "color":
            color = self.color if name == "color" else name
            out.append(("poly", arc(x + 16 * u, y + 16 * u, 8 * u, 0, 360), color))
            out.append(("line", arc(x + 16 * u, y + 16 * u, 8 * u, 0, 360), "#ffffff", u, .5))
            if name == self.color:
                out.append(("line", arc(x + 16 * u, y + 16 * u, 11.5 * u, 0, 360), TEXT, 1.5 * u, 1))
        for points in ICONS.get(name, ()):
            out.append(("line", tuple((y if i % 2 else x) + v * u for i, v in enumerate(points)), ink, 1.7 * u, 1))
        return out

    def scene(self):
        u, box = self.u, self.box()
        if not box:
            text = tr("Select an area. Esc cancels.")
            return self.label((self.size[0] - self.label_width(text)) / 2, 60 * u, text)
        x0, y0, x1, y1 = box
        out = [("line", (x0 - u, y0 - u, x1 + u, y0 - u, x1 + u, y1 + u, x0 - u, y1 + u, x0 - u, y0 - u),
                TEXT, u, 1)]
        for x in (x0, (x0 + x1) / 2, x1):
            for y in (y0, (y0 + y1) / 2, y1):
                if (x, y) != ((x0 + x1) / 2, (y0 + y1) / 2):
                    out.append(("poly", arc(x, y, 5 * u, 0, 360), PANEL))
                    out.append(("poly", arc(x, y, 3.8 * u, 0, 360), TEXT))
        k = self.surface.scale
        out += self.label(x0, max(y0 - 34 * u, 4 * u), f"{round(x1 * k) - round(x0 * k)} × {round(y1 * k) - round(y0 * k)}")
        out += self.annotations()
        if self.typing:
            x, y = self.typing[2][0]
            _, _, _, ty = bounds(("text", (x, y), "", 20 * u, self.typing[3]))
            out.append(("line", (x - 5 * u, y, x - 5 * u, ty), TEXT, 2 * u, 1))  # shows that typing is in progress
        panels, buttons = self.layout()
        for panel in panels:
            out += self.panel(*panel)
        if "color" in buttons:
            x, y = buttons["color"]
            y -= PAD * u
            out.append(("line", (x + 6 * u, y, x + 26 * u, y), "#ffffff", u, .16))
        for name, (x, y) in buttons.items():
            out += self.button(name, x, y)
        if self.hover in HINTS and self.hover in buttons and not (self.hover == "color" and self.palette):
            x, y = buttons[self.hover]
            hint = tr(HINTS[self.hover]).format(MOD)
            width = self.label_width(hint)
            x, y = (x - width - 14 * u, y + 3 * u) if self.hover in SIDE else (x + 16 * u - width / 2, y - 40 * u)
            out += self.label(min(max(x, 4 * u), self.size[0] - width - 4 * u), max(y, 4 * u), hint)
        return out

    def label_width(self, text):
        return self.surface.text_width(text, 13 * self.u) + 20 * self.u

    def label(self, x, y, text):
        u = self.u
        return [*self.panel(x, y, x + self.label_width(text), y + 26 * u, 7),
                ("ui", (x + 10 * u, y + 5 * u), TEXT, 13 * u, text)]

    def refresh(self):
        self.surface.shade(self.box() or (0, 0, 0, 0))
        self.surface.draw(self.scene())

    # --- mouse ---
    def clamp(self, p, box=None):
        if box:
            return min(max(p[0], box[0]), box[2]), min(max(p[1], box[1]), box[3])
        # the last pixel of the screen must be selectable, but the mouse only reaches size - 1
        return tuple(size if v >= size - 1 else max(v, 0) for v, size in zip(p, self.size))

    def button_at(self, p):
        b, found = B * self.u, None
        for name, (x, y) in self.buttons().items():
            if x <= p[0] < x + b and y <= p[1] < y + b:
                found = name  # the palette is last, so it is on top
        return found

    def zone(self, p):
        """Edges under the mouse (e.g. "rb"), "in" inside, "" outside the selection."""
        if not self.raw:
            return ""
        x0, y0, x1, y1 = self.box()
        t = 5 * self.u
        if not (x0 - t <= p[0] <= x1 + t and y0 - t <= p[1] <= y1 + t):
            return ""
        edges = "r" if abs(p[0] - x1) <= t else "l" if abs(p[0] - x0) <= t else ""
        edges += "b" if abs(p[1] - y1) <= t else "t" if abs(p[1] - y0) <= t else ""
        return edges or "in"

    def cursor(self, p):
        zone = self.zone(p)
        if self.button_at(p):
            return "arrow"
        if zone in ("l", "r"):
            return "sb_h_double_arrow"
        if zone in ("t", "b"):
            return "sb_v_double_arrow"
        return "fleur" if zone and not (zone == "in" and self.tool) else "crosshair"

    def move(self, p):
        hover = self.button_at(p)
        if hover != self.hover:
            self.hover = hover
            self.refresh()

    def press(self, p):
        p = self.clamp(p)
        name = self.button_at(p)
        if name:
            self.click(name)
            return
        if any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for x0, y0, x1, y1 in self.layout()[0]):
            return  # panel padding
        self.end_typing()
        self.palette = False
        zone = self.zone(p)
        if zone == "in" and self.tool == "text":
            self.typing = ["text", self.color, [p], ""]
            self.items.append(self.typing)
        elif zone == "in" and self.tool:
            self.items.append([self.tool, self.color, [p, p], ""])
            self.dragging = "draw"
        elif zone:
            self.dragging = zone
        elif not self.tool or not self.raw:
            self.raw = [*p, *p]
            self.dragging = "rb"
        self.last = p
        self.refresh()

    def drag(self, p):
        p = self.clamp(p)
        if self.dragging == "draw":
            points, p = self.items[-1][2], self.clamp(p, self.box())
            if self.items[-1][0] in ("pen", "marker"):
                points.append(p)
            else:
                points[-1] = p
        elif self.dragging == "in":
            x0, y0, x1, y1 = self.raw = list(self.box())
            dx = min(max(p[0] - self.last[0], -x0), self.size[0] - x1)
            dy = min(max(p[1] - self.last[1], -y0), self.size[1] - y1)
            self.raw = [x0 + dx, y0 + dy, x1 + dx, y1 + dy]
            p = self.last[0] + dx, self.last[1] + dy
        elif self.dragging:
            for edge in self.dragging:
                self.raw["ltrb".index(edge)] = p["tb".count(edge)]
        else:
            return
        self.last = p
        self.refresh()

    def release(self, p):
        if self.dragging == "draw":
            tool, _, points, _ = self.items[-1]
            if tool not in ("pen", "marker") and points[0] == points[-1]:
                self.items.pop()
        elif self.dragging:
            self.raw = list(self.box())
            if min(self.raw[2] - self.raw[0], self.raw[3] - self.raw[1]) < 3:  # a click without dragging
                self.raw = None
        self.dragging = None
        self.refresh()

    # --- commands ---
    def click(self, name):
        self.end_typing()
        if name in TOOLS:
            self.tool = None if self.tool == name else name  # clicking again goes back to moving
        if name in COLORS:
            self.color = name
        self.palette = name == "color" and not self.palette
        if name == "undo" and self.items:
            self.items.pop()
        elif name == "all":
            self.raw = [0, 0, *self.size]
        elif name == "cancel" or (name in ("copy", "save", "record") and self.raw):
            self.on_done(name)
            return
        self.refresh()

    def end_typing(self):
        if self.typing and not self.typing[3].strip():
            self.items.remove(self.typing)
        self.typing = None

    def key(self, keysym, char, command):
        if self.dragging:
            return
        if command:
            name = COMMANDS.get(keysym.lower())
            if name and (name in self.bottom or name in ("undo", "all")):
                self.click(name)
            return
        if not self.typing:
            if keysym in ("Return", "KP_Enter"):
                self.click("record" if self.record else "save")
            elif keysym == "Escape" and self.palette:
                self.palette = False
                self.refresh()
            elif keysym == "Escape":
                self.click("cancel")
            return
        if keysym == "Escape":
            self.end_typing()
        elif keysym == "BackSpace":
            self.typing[3] = self.typing[3][:-1]
        elif keysym in ("Return", "KP_Enter"):
            self.typing[3] += "\n"
        elif char and char.isprintable():
            self.typing[3] += char
        self.refresh()


def changed(old, new):
    """How many leading shapes stay unchanged."""
    same = 0
    while same < min(len(old), len(new)) and old[same] == new[same]:
        same += 1
    return same


def outside(area, hole):
    """Four rectangles: area without hole."""
    x0, y0, x1, y1 = area
    hx0, hx1 = (min(max(x, x0), x1) for x in hole[::2])
    hy0, hy1 = (min(max(y, y0), y1) for y in hole[1::2])
    return (x0, y0, x1, hy0), (x0, hy1, x1, y1), (x0, hy0, hx0, hy1), (hx1, hy0, x1, hy1)


if MAC:
    import objc
    from AppKit import (
        NSApp, NSBezierPath, NSBox, NSColor, NSFont, NSFontAttributeName, NSForegroundColorAttributeName, NSImage,
        NSImageView, NSMakeRect, NSRectFill, NSStatusWindowLevel, NSString, NSWorkspace)

    from menubar import activate

    def ns_color(color, alpha=1):
        r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
        return NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, alpha)

    def ui_font(size):
        return NSFont.systemFontOfSize_weight_(size, .23)  # medium

    def draw_shapes(shapes, dirty):
        x, y, w, h = dirty.origin.x, dirty.origin.y, dirty.size.width, dirty.size.height
        for shape in shapes:
            x0, y0, x1, y1 = bounds(shape)
            if x0 > x + w or x1 < x or y0 > y + h or y1 < y:
                continue
            kind, points, color, *rest = shape
            if kind in ("text", "ui"):
                size, text = rest
                NSString.stringWithString_(text).drawAtPoint_withAttributes_(points, {
                    NSFontAttributeName: ui_font(size) if kind == "ui" else NSFont.fontWithName_size_("Arial", size),
                    NSForegroundColorAttributeName: ns_color(color)})
                continue
            if kind == "block":
                ns_color(color).set()
                NSRectFill(NSMakeRect(points[0], points[1], points[2] - points[0], points[3] - points[1]))
                continue
            path = NSBezierPath.bezierPath()
            path.moveToPoint_(points[:2])
            for i in range(2, len(points), 2):
                path.lineToPoint_(points[i:i + 2])
            if kind == "poly":
                ns_color(color).set()
                path.fill()
            else:
                path.setLineWidth_(rest[0])
                path.setLineCapStyle_(1)
                path.setLineJoinStyle_(1)
                ns_color(color, rest[1]).set()
                path.stroke()

    class Drawing(objc.lookUpClass("NSView")):
        def isFlipped(self):
            return True

        def hitTest_(self, _):
            return None  # the Tk window underneath handles the mouse

        def drawRect_(self, dirty):
            draw_shapes(self.shapes, dirty)

    class Surface:
        def __init__(self, top, im, size, path):
            self.im, self.size, self.scale = im, size, im.width / size[0]
            title = f"Dumpy {top}"  # closed windows stay on the list for a while, so the title has to differ every time
            top.title(title)
            top.update_idletasks()
            self.window = next(w for w in NSApp.windows() if w.title() == title)
            self.window.setLevel_(NSStatusWindowLevel + 1)  # above the menu bar and the Dock
            self.window.setCollectionBehavior_(1 | 1 << 8)  # all desktops, also full screen
            frame = NSMakeRect(0, 0, *size)
            picture = NSImageView.alloc().initWithFrame_(frame)
            picture.setImageScaling_(1)  # fill the whole window
            picture.setImage_(NSImage.alloc().initWithContentsOfFile_(str(path)))
            self.drawing = Drawing.alloc().initWithFrame_(frame)
            self.drawing.shapes = []
            self.shades = []
            for _ in range(4):
                box = NSBox.alloc().initWithFrame_(NSMakeRect(0, 0, 0, 0))
                box.setBoxType_(4)  # plain filled rectangle
                box.setBorderWidth_(0)
                box.setFillColor_(NSColor.colorWithWhite_alpha_(0, .5))
                self.shades.append(box)
            for view in (*self.shades, self.drawing):
                picture.addSubview_(view)
            cover = Cover.alloc().initWithFrame_(frame)
            cover.addSubview_(picture)
            self.window.contentView().addSubview_(cover)

        def text_width(self, text, size):
            return NSString.stringWithString_(text).sizeWithAttributes_({NSFontAttributeName: ui_font(size)}).width

        def shade(self, hole):
            for box, (x0, y0, x1, y1) in zip(self.shades, outside((0, 0, *self.size), hole)):
                box.setFrame_(NSMakeRect(x0, self.size[1] - y1, x1 - x0, y1 - y0))

        def draw(self, shapes):
            same = changed(self.drawing.shapes, shapes)
            boxes = [bounds(s) for s in self.drawing.shapes[same:] + shapes[same:]]
            self.drawing.shapes = shapes
            for x0, y0, x1, y1 in boxes:
                self.drawing.setNeedsDisplayInRect_(NSMakeRect(x0, y0, x1 - x0, y1 - y0))

    class Cover(objc.lookUpClass("NSView")):
        def hitTest_(self, _):
            return None

else:
    class Surface:
        def __init__(self, top, im, size, path):
            self.im, self.size, self.scale = im, size, 1
            self.canvas = tk.Canvas(top, highlightthickness=0)
            self.canvas.pack(fill="both", expand=True)
            self.bright, self.dark, self.view = (
                ImageTk.PhotoImage(i) for i in (im, im.point(lambda v: v // 2), im.point(lambda v: v // 2)))
            self.hole = (0, 0, 0, 0)
            self.canvas.create_image(0, 0, image=self.view, anchor="nw")
            self.shapes, self.ids = [], []
            self.font_scale = _linux_scale(top) if LINUX else 1.0
            self.ui_font = "Noto Sans" if LINUX else "Segoe UI"
            self.layer = lru_cache(300)(self.layer)  # the same buttons come back with every mouse move

        def text_width(self, text, size):
            return tkfont.Font(self.canvas, (self.ui_font, -round(size / self.font_scale))).measure(text)

        def shade(self, hole):
            # only strips that entered or left the selection are replaced, which makes this fast
            hole = tuple(round(v) for v in hole)
            for source, parts in ((self.dark, outside(self.hole, hole)), (self.bright, outside(hole, self.hole))):
                for x0, y0, x1, y1 in parts:
                    if x0 < x1 and y0 < y1:
                        self.canvas.tk.call(self.view, "copy", source, "-from", x0, y0, x1, y1, "-to", x0, y0)
            self.hole = hole

        def draw(self, shapes):
            same = changed(self.shapes, shapes)
            for item, _ in self.ids[same:]:
                self.canvas.delete(item)
            self.ids[same:] = [self.add(s) for s in shapes[same:]]
            self.shapes = shapes

        def add(self, shape):
            """(id, image): the image has to be kept, because Tk does not store it."""
            kind, points, color, *rest = shape
            if kind in ("text", "ui"):
                font = self.ui_font if kind == "ui" else "Arial"
                size = rest[0] / self.font_scale if kind == "ui" else rest[0]
                return self.canvas.create_text(*points, text=rest[1], fill=color, anchor="nw",
                                               font=(font, -round(size))), None
            if kind == "block":
                return self.canvas.create_rectangle(*points, fill=color, width=0), None
            x0, y0, x1, y1 = bounds(shape)
            # Tk on Windows has no anti-aliasing; large shapes stay raw, because images for them would slow drawing down
            if (x1 - x0) * (y1 - y0) < 250_000 or kind == "line" and rest[1] < 1:
                photo = self.layer(shape)
                return self.canvas.create_image(math.floor(x0), math.floor(y0), image=photo, anchor="nw"), photo
            if kind == "poly":
                return self.canvas.create_polygon(*points, fill=color), None
            return self.canvas.create_line(*points, fill=color, width=rest[0], capstyle="round",
                                           joinstyle="round"), None

        def layer(self, shape):
            x0, y0, x1, y1 = bounds(shape)
            mask = shape_mask(shape, 1, (math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1)))
            im = Image.new("RGBA", mask.size, shape[2])
            im.putalpha(mask)
            return ImageTk.PhotoImage(im)


def _linux_scale(widget):
    import re
    import shutil
    import subprocess
    if shutil.which("xrdb"):
        out = subprocess.run(["xrdb", "-query"], capture_output=True, text=True, errors="replace").stdout
        m = re.search(r"Xft\.dpi:\s*([\d.]+)", out)
        if m:
            return max(1.0, float(m[1]) / 96.0)
    return max(1.0, widget.winfo_fpixels("1i") / 96.0)


def edit(root, im, origin, size, screens, path=None, record=False):
    """Shows the frozen screen im. Returns ("save" or "copy", final image), or None if cancelled.
    With record=True only an area is chosen: returns (x, y, width, height) in pixels of im.

    origin and size: overlay position in Tk coordinates, screens: screen rectangles relative to origin,
    path: file with im (needed only on macOS).
    """
    result = []
    previous = NSWorkspace.sharedWorkspace().frontmostApplication() if MAC else None
    top = tk.Toplevel(root, bg="black")
    try:
        top.withdraw()
        if MAC:  # overrideredirect on macOS takes the keyboard away from the window
            root.tk.call("wm", "attributes", top, "-stylemask", "")
        else:
            top.overrideredirect(True)
        top.geometry(f"{size[0]}x{size[1]}+{origin[0]}+{origin[1]}")
        surface = Surface(top, im, size, path)

        def done(action):
            result.append(action)
            top.destroy()

        scale = 1 if MAC else _linux_scale(top) if LINUX else top.winfo_fpixels("1i") / 96
        editor = Editor(surface, size, screens, scale, done, record)

        def move(e):
            editor.move((e.x, e.y))
            top.configure(cursor=editor.cursor((e.x, e.y)))

        top.bind("<Motion>", move)
        top.bind("<ButtonPress-1>", lambda e: editor.press((e.x, e.y)))
        top.bind("<B1-Motion>", lambda e: editor.drag((e.x, e.y)))
        top.bind("<ButtonRelease-1>", lambda e: editor.release((e.x, e.y)))
        top.bind("<KeyPress>", lambda e: editor.key(e.keysym, e.char, bool(e.state & (8 if MAC else 4))
                                                    and not (not MAC and e.state & 0x20000)))  # AltGr = Ctrl+Alt
        top.configure(cursor="crosshair")
        top.deiconify()
        if MAC:
            activate()
            surface.window.makeKeyAndOrderFront_(None)
        else:
            top.attributes("-topmost", True)
        top.focus_force()
        root.wait_window(top)
    except BaseException:
        top.destroy()  # a full-screen overlay must not stay after an error
        raise
    finally:
        if previous:
            previous.activateWithOptions_(0)
    if result in ([], ["cancel"]):  # [] when the app was closed in the meantime
        return None
    if record:
        x0, y0, x1, y1 = (round(v * surface.scale) for v in editor.box())
        return x0, y0, x1 - x0, y1 - y0
    return result[0], render(im, editor.annotations(), surface.scale, editor.box())
