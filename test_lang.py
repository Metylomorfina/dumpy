"""python test_lang.py"""
import ast
import string
from pathlib import Path

import app
import batch
import corner
import editor
from lang import PL

used = [*editor.HINTS.values(), *app.App.HOTKEY_ACTIONS.values(), *(zone[0] for zone in corner.ZONES.values()),
        *batch.AUDIO_LABELS.values()]
for path in Path(__file__).parent.glob("*.py"):
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr" \
                and isinstance(node.args[0], ast.Constant):
            used.append(node.args[0].value)
assert set(used) <= set(PL), f"not translated: {set(used) - set(PL)}"


def fields(text):
    return [f[1:3] for f in string.Formatter().parse(text) if f[1] is not None]


for en, pl in PL.items():
    assert fields(pl) == fields(en), en
app.lang.current = "pl"
for option in [*app.IMAGE, *app.VIDEO]:
    for part in option.replace(": ", ", ").split(", "):
        part = {"lossless": "none"}.get(part, part.removeprefix("loss ").removeprefix("time "))
        text = app.tr_option(part)
        assert " to " not in text and "approx." not in text, text
        assert part in PL or part == "WebP" or any(c.isdigit() for c in part), part
print("OK")
