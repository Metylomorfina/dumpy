"""python test_corner.py"""
import corner

MAIN, LEFT, ABOVE = ("Main", 0, 0, 1920, 1080), ("Left", -2560, -200, 2560, 1440), ("Above", 0, 1080, 1920, 1080)


class Panel:
    size = corner.WIDTH, corner.HEIGHT

    def __init__(self, root, on_drop):
        self.shown, self.at, self.found = None, (0, 0, False), [MAIN, LEFT, ABOVE]

    def mouse(self):
        return self.at

    def monitors(self):
        return self.found

    def show(self, text, x, bottom):
        self.shown = text, x, bottom

    def hide(self):
        self.shown = None


corner.Panel = Panel


def drag(monitor, x, y, pressed=True, found=(MAIN, LEFT, ABOVE)):
    """Where the panel appears after dragging to (x, y)."""
    c = corner.Corner(None, None, monitor)
    c.panel.at, c.panel.found = (x, y, pressed), list(found)
    c.tick()
    return c.panel.shown


assert drag("Left", -2560, -200) == (None, -2560, -200)
assert drag("Left", 0, 0) is None, "only the chosen monitor has the corner"
assert drag("Left", -2560, -200, pressed=False) is None
assert drag("Above", 5, 1085) == (None, 0, 1080)
for name in ("", "Main", "Unplugged"):
    assert drag(name, 3, 3) == (None, 0, 0), name
assert drag("Left", 3, 3, found=[MAIN]) == (None, 0, 0), "disconnected: back to the main one"
assert drag("Main", 3, 3, found=[]) == (None, 0, 0)
# the pointer does not stop at an edge shared with another monitor
assert drag("Main", 50, 3) and not drag("Main", 50, 3, found=[MAIN]) and not drag("Left", -2510, -197)

c = corner.Corner(None, None, "Left")
c.message("text")
assert c.panel.shown == ("text", -2560, -200)
c.panel.at = -2400, -100, True  # over the panel: stays
c.hide_at = corner.time.monotonic() - 1
c.tick()
assert c.panel.shown and c.hide_at > corner.time.monotonic()
c.panel.at = 100, 100, False
c.hide_at = 0
c.tick()
assert c.panel.shown is None
print("OK")
