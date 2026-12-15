"""python test_editor.py"""
from PIL import Image, ImageChops

import editor


class Surface:
    scale = 2

    def text_width(self, text, size):
        return len(text) * 8

    def shade(self, hole):
        self.hole = hole

    def draw(self, shapes):
        self.shapes = shapes


W, H = 1000, 600


def new():
    e = editor.Editor(Surface(), (W, H), [(0, 0, W, H)], 1, done.append)
    stroke(e, (500, 400), (200, 100))  # from right to left
    return e


def stroke(e, *points):
    e.press(points[0])
    for p in points[1:]:
        e.drag(p)
    e.release(points[-1])


done = []
e = new()
assert e.box() == (200, 100, 500, 400) == e.surface.hole
stroke(e, (500, 250), (600, 300))  # right edge: only x changes
assert e.box() == (200, 100, 600, 400)
stroke(e, (200, 100), (700, 450))  # a corner dragged past the opposite one
assert e.box() == (600, 400, 700, 450)
stroke(e, (650, 425), (5000, 425))  # moving stops at the edge of the screen
assert e.box() == (900, 400, 1000, 450)
stroke(e, (10, 10), (10, 10))  # a click alone clears the selection
assert e.box() is None and not e.buttons()
e.key("Return", "\r", False)
assert not done, "nothing to save without a selection"
e.key("a", "", True)
assert e.box() == (0, 0, W, H)
stroke(e, (W, H), (300, 300))
stroke(e, (300, 300), (W - 1, H - 1))
assert e.box() == (0, 0, W, H), "the mouse only reaches size - 1"

# drawing with the buttons, as with a mouse
e = new()
for i, tool in enumerate(editor.TOOLS):
    x, y = e.buttons()[tool]
    stroke(e, (x + 5, y + 5))
    assert e.tool == tool
    stroke(e, (250, 150 + i * 30), (300, 140 + i * 30), (9999, 160 + i * 30))
    assert e.tool == tool and len(e.items) == i + 1, tool
    assert all(200 <= x <= 500 for x, _ in e.items[-1][2]), "the drawing stays within the selection"
for keysym, char in (("z", "Z"), ("aogonek", "ą"), ("Return", "\r"), ("x", "x"), ("y", "y"), ("BackSpace", "\b")):
    e.key(keysym, char, False)
assert e.items[-1][3] == "Zą\nx"
e.key("Escape", "\x1b", False)
assert not done and not e.typing, "Esc finishes typing first"
stroke(e, (300, 350))
e.key("z", "", True)  # empty text disappears on its own, undo leaves the previous one
assert len(e.items) == 5
e.click("text"), e.click("line")
stroke(e, (250, 350), (250, 350))
assert len(e.items) == 5, "a line without length"
x, y = e.buttons()["color"]
stroke(e, (x + 5, y + 5))
x, y = e.buttons()["#1e88e5"]
stroke(e, (x + 5, y + 5))
assert e.color == "#1e88e5" and not e.palette
e.click("color")
e.key("Escape", "\x1b", False)
assert not done and not e.palette, "Esc closes the palette first"
x, y = e.layout()[0][0][:2]
stroke(e, (x + 2, y + 2), (50, 50))
assert e.box() == (200, 100, 500, 400), "panel padding does not start a new selection"
e.key("s", "", True)
assert done == ["save"]

# the result: a full-resolution crop, pixels outside the drawing untouched
im = Image.effect_noise((W * 2, H * 2), 60).convert("RGB")
im.info["icc_profile"] = b"profil"
plain = im.crop((400, 200, 1000, 800))
out = editor.render(im, [], 2, e.box())
assert out.size == (600, 600) and ImageChops.difference(out, plain).getbbox() is None
assert out.info["icc_profile"] == b"profil"
for item in e.items + [["text", "#000000", [(250, 350)], "Zażółć"]]:
    shape = editor.shapes(*item, 1)
    out = editor.render(im, shape, 2, e.box())
    diff = ImageChops.difference(out, plain).getbbox()
    areas = [editor.bounds(s) for s in shape]
    assert diff, item[0]
    assert diff[0] >= min(a[0] for a in areas) * 2 - 401 and diff[1] >= min(a[1] for a in areas) * 2 - 201, item[0]
    assert diff[2] <= max(a[2] for a in areas) * 2 - 399 and diff[3] <= max(a[3] for a in areas) * 2 - 199, item[0]

# area without hole: every point covered exactly once
for hole in ((2, 3, 6, 7), (0, 0, 0, 0), (-5, 2, 4, 30), (20, 20, 30, 30), (0, 0, 10, 10), (4, -3, 12, 5)):
    for x in range(10):
        for y in range(10):
            hits = sum(a <= x < c and b <= y < d for a, b, c, d in editor.outside((0, 0, 10, 10), hole))
            assert hits == (not (hole[0] <= x < hole[2] and hole[1] <= y < hole[3])), (hole, x, y)

# the bars are always on screen and never overlap
for x0 in range(0, 1000, 90):
    for y0 in range(0, 600, 70):
        for w, h in ((5, 5), (80, 300), (W, H)):
            box = x0, y0, min(x0 + w, W), min(y0 + h, H)
            (sx, sy), (bx, by) = editor.place_bars(box, (0, 0, W, H), (42, 276), (106, 42), 10)
            assert 0 <= sx <= W - 42 and 0 <= sy <= H - 276 and 0 <= bx and by <= H - 42, box
            assert bx + 106 <= sx, box
print("OK")
