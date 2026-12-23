"""Native Wayland bottom-left drop-to-compress corner using GTK 3 + gtk-layer-shell.

Runs on the shared GLib MainLoop from dbus_linux (never starts a second MainLoop).
When idle it is a tiny 16x16 invisible drop trigger in the bottom-left corner;
dragging any file into it expands the 4-zone panel (extract, trim, compress, clean).
"""
import threading
import urllib.parse
from pathlib import Path

from lang import tr

WIDTH, HEIGHT = 400, 132
HOT_W, HOT_H = 16, 16
ZONES = (
    ("extract", "Extract sound", 0, 0),
    ("trim", "Trim", 1, 0),
    ("compress", "Compress", 0, 1),
    ("clean", "Remove metadata", 1, 1),
)

try:
    import gi
    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import Gdk, GLib, Gtk, GtkLayerShell
    AVAILABLE = True
except (ImportError, ValueError):
    AVAILABLE = False

if AVAILABLE:
    import dbus_linux


class Panel:
    """Drop-in replacement for corner.Panel on Linux Wayland."""

    size = WIDTH, HEIGHT

    def __init__(self, root, on_drop):
        self.root = root
        self.on_drop = on_drop
        self._available = AVAILABLE
        self._win = None
        self._stack = None
        self._msg_label = None
        self._zone_labels = {}
        self._hide_id = None
        self._expanded = False
        if not AVAILABLE:
            return
        ready = threading.Event()
        dbus_linux.call(lambda _bus: (self._init_gtk(), ready.set()))
        ready.wait(timeout=3)

    def _apply_css(self):
        css = b"""
        window, .dumpy-clear { background-color: rgba(0, 0, 0, 0); }
        .dumpy-panel {
            background-color: rgba(30, 30, 30, 0.94);
            border-top-right-radius: 14px;
            padding: 6px;
        }
        .dumpy-zone {
            background-color: rgba(46, 46, 46, 0.96);
            border-radius: 10px;
            padding: 8px 12px;
            color: #f2f2f2;
            font-size: 13px;
        }
        .dumpy-zone.hover {
            background-color: rgba(69, 69, 69, 0.98);
        }
        .dumpy-msg {
            background-color: rgba(30, 30, 30, 0.94);
            border-top-right-radius: 14px;
            color: #f2f2f2;
            font-size: 13px;
            padding: 12px 16px;
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def _init_gtk(self):
        if not Gtk.init_check()[0]:
            self._available = False
            return
        self._apply_css()
        win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        win.set_app_paintable(True)
        visual = win.get_screen().get_rgba_visual()
        if visual:
            win.set_visual(visual)
        win.get_style_context().add_class("dumpy-clear")

        GtkLayerShell.init_for_window(win)
        GtkLayerShell.set_namespace(win, "dumpy-corner")
        GtkLayerShell.set_layer(win, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.BOTTOM, True)
        GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.LEFT, True)
        GtkLayerShell.set_exclusive_zone(win, -1)
        GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.NONE)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)

        # Collapsed invisible drop trigger in the exact bottom-left corner
        trigger = Gtk.EventBox()
        trigger.set_visible_window(False)
        trigger.set_size_request(HOT_W, HOT_H)
        trigger.drag_dest_set(Gtk.DestDefaults.MOTION, [], Gdk.DragAction.COPY)
        trigger.drag_dest_add_uri_targets()
        trigger.connect("drag-motion", self._on_trigger_motion)
        self._stack.add_named(trigger, "hot")

        # Expanded 4-zone drop panel
        grid = Gtk.Grid()
        grid.set_row_spacing(6)
        grid.set_column_spacing(6)
        grid.set_row_homogeneous(True)
        grid.set_column_homogeneous(True)
        grid.set_size_request(WIDTH, HEIGHT)
        grid.get_style_context().add_class("dumpy-panel")
        for action, title, col, row in ZONES:
            box = Gtk.EventBox()
            box.get_style_context().add_class("dumpy-zone")
            lbl = Gtk.Label(label=tr(title))
            lbl.set_xalign(0.5)
            lbl.set_yalign(0.5)
            box.add(lbl)
            box.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
            box.drag_dest_add_uri_targets()
            box.connect("drag-motion", self._on_zone_motion)
            box.connect("drag-leave", self._on_zone_leave)
            box.connect("drag-data-received", self._on_zone_drop, action)
            grid.attach(box, col, row, 1, 1)
            self._zone_labels[action] = lbl
        self._stack.add_named(grid, "zones")

        # Message toast view
        self._msg_label = Gtk.Label(label="")
        self._msg_label.set_line_wrap(True)
        self._msg_label.set_max_width_chars(44)
        self._msg_label.set_size_request(WIDTH, HEIGHT)
        self._msg_label.get_style_context().add_class("dumpy-msg")
        self._stack.add_named(self._msg_label, "msg")

        self._stack.set_visible_child_name("hot")
        win.add(self._stack)
        win.show_all()
        self._win = win

    def _cancel_hide(self):
        if self._hide_id is not None:
            GLib.source_remove(self._hide_id)
            self._hide_id = None

    def _schedule_hide(self, ms=600):
        self._cancel_hide()
        self._hide_id = GLib.timeout_add(ms, self._collapse)

    def _collapse(self):
        self._hide_id = None
        if self._win and self._stack:
            self._stack.set_visible_child_name("hot")
            self._win.resize(HOT_W, HOT_H)
            self._expanded = False
        return False

    def _refresh_labels(self):
        for action, title, _, _ in ZONES:
            if action in self._zone_labels:
                self._zone_labels[action].set_text(tr(title))

    def _on_trigger_motion(self, _widget, _context, _x, _y, _time):
        self._cancel_hide()
        if not self._expanded:
            self._refresh_labels()
            self._stack.set_visible_child_name("zones")
            self._win.resize(WIDTH, HEIGHT)
            self._expanded = True
        self._schedule_hide(800)
        return True

    def _on_zone_motion(self, widget, _context, _x, _y, _time):
        self._cancel_hide()
        widget.get_style_context().add_class("hover")
        return True

    def _on_zone_leave(self, widget, _context, _time):
        widget.get_style_context().remove_class("hover")
        self._schedule_hide(600)

    def _on_zone_drop(self, widget, context, _x, _y, data, _info, time_, action):
        widget.get_style_context().remove_class("hover")
        uris = data.get_uris() if data else []
        paths = []
        for uri in uris:
            parsed = urllib.parse.urlparse(uri)
            if parsed.scheme == "file":
                p = urllib.parse.unquote(parsed.path)
                if Path(p).exists():
                    paths.append(p)
        Gtk.drag_finish(context, bool(paths), False, time_)
        self._collapse()
        if paths:
            self.on_drop(paths, action)

    # --- corner.Panel interface used by Corner ---
    def mouse(self):
        return -1, -1, False

    def monitors(self):
        import system
        return [(name, x0, self.root.winfo_screenheight() - y1, x1 - x0, y1 - y0)
                for name, (x0, y0, x1, y1) in system.monitors()]

    def show(self, text, left, bottom):
        if not self._available:
            return

        def do(_bus):
            if not self._win or not self._stack:
                return
            self._cancel_hide()
            if text is None:
                self._refresh_labels()
                self._stack.set_visible_child_name("zones")
                self._win.resize(WIDTH, HEIGHT)
                self._expanded = True
            else:
                self._msg_label.set_text(text)
                self._stack.set_visible_child_name("msg")
                self._win.resize(WIDTH, HEIGHT)
                self._expanded = True
                self._schedule_hide(4000)

        dbus_linux.call(do)

    def hide(self):
        if not self._available:
            return
        dbus_linux.call(lambda _bus: (self._cancel_hide(), self._collapse()))
