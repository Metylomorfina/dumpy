"""python test_ui.py; the window is never shown"""
import tkinter as tk

import corner
import ui

root = tk.Tk()
root.withdraw()
ui.setup(root)
clicks = []


def click(widget, inside=True):
    widget.change(pressed=True)
    if not inside:
        widget.change(pressed=False)  # the pointer left before the release
    widget.release(None)


button = ui.Button(root, "Save", lambda: clicks.append("button"), icon="record")
click(button)
click(button, inside=False)
button.state(["disabled"])
click(button)
button.state(["!disabled"])
button.invoke()  # Space and Enter
assert clicks == ["button"] * 2
width = int(button["width"])
button.text = "A much longer title"
assert int(button["width"]) > width

value = tk.StringVar(value="a")
rows = [ui.Choice(root, [(36, name)], value, name, lambda: clicks.append(value.get())) for name in "ab"]
click(rows[1])
assert value.get() == "b" and clicks[-1] == "b" and [row.chosen() for row in rows] == [False, True]

on = tk.BooleanVar(value=False)
switch = ui.Switch(root, "Sound", on, lambda: clicks.append(on.get()))
click(switch)
click(switch)
assert clicks[-2:] == [True, False] and not on.get()
switch.state(["disabled"])
click(switch)
assert not on.get()

for widget in (*rows, switch):  # rebuilding the window in another language must not leave anything behind
    widget.destroy()
assert not value.trace_info() and not on.trace_info()

# every zone has an icon and stays within its quarter of the panel
for u in (1, 1.5):
    for action in corner.ZONES:
        for shape in corner.tile(action, True, u):
            points = shape[1]
            assert 0 <= min(points) and max(points[::2]) <= corner.WIDTH / 2 * u and max(points[1::2]) <= corner.HEIGHT / 2 * u
for shape in (ui.box(0, 0, 30, 20, 5, "#ffffff"), *ui.icon("trim", 0, 0, 20, "#ffffff")):
    ui.paint(button, [shape])
bar = ui.Progress(root)
bar.value = 0.5
assert bar.value == 0.5
bar.value = 2.0
assert bar.value == 1.0
bar.value = -1.0
assert bar.value == 0.0
root.destroy()
print("OK")
