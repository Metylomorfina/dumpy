"""Native KDE / freedesktop StatusNotifierItem tray icon for Linux (D-Bus + GLib, no pystray needed)."""
import os
import threading
from pathlib import Path

import dbus
import dbus.service

import dbus_linux
from lang import tr

CONTROL_NAME = "local.dumpy.Control"
CONTROL_PATH = "/Control"
RECORDING_FILE = Path.home() / ".cache" / "dumpy" / "recording"


def _write_recording_state(on):
    try:
        if on:
            RECORDING_FILE.parent.mkdir(parents=True, exist_ok=True)
            RECORDING_FILE.write_text("1\n", "utf-8")
        else:
            RECORDING_FILE.unlink(missing_ok=True)
    except OSError:
        pass


class _ControlObject(dbus.service.Object):
    def __init__(self, bus, on_click, state):
        super().__init__(bus, CONTROL_PATH)
        self._on_click = on_click
        self._state = state

    @dbus.service.method(CONTROL_NAME, in_signature="s", out_signature="")
    def Trigger(self, action):
        self._on_click(str(action))

    @dbus.service.method(CONTROL_NAME, in_signature="", out_signature="b")
    def IsRecording(self):
        return dbus.Boolean(bool(self._state["recording"]))

SNI_IFACE = "org.kde.StatusNotifierItem"
MENU_IFACE = "com.canonical.dbusmenu"
PROPS_IFACE = "org.freedesktop.DBus.Properties"
WATCHER_NAME = "org.kde.StatusNotifierWatcher"
WATCHER_PATH = "/StatusNotifierWatcher"


def _argb_icon(recording, size=32):
    """Renders Dumpy's 32x32 ARGB32 (big-endian) tray icon in pure Python."""
    bg = (255, 198, 40, 40) if recording else (255, 13, 59, 62)
    fg = (255, 255, 255, 255)
    accent = (255, 37, 226, 168)
    buf = bytearray(size * size * 4)
    r = size * 0.22

    def put(x, y, color):
        i = (y * size + x) * 4
        buf[i:i + 4] = bytes(color)

    for y in range(size):
        for x in range(size):
            # rounded square bounds
            dx = max(r - x, 0, x - (size - 1 - r))
            dy = max(r - y, 0, y - (size - 1 - r))
            if dx * dx + dy * dy > r * r:
                continue
            put(x, y, bg)
            if recording:
                if size * 0.31 <= x <= size * 0.69 and size * 0.31 <= y <= size * 0.69:
                    put(x, y, fg)
            else:
                # white L-corner frame
                if (size * 0.19 <= x <= size * 0.31 and size * 0.19 <= y <= size * 0.81) or (
                    size * 0.19 <= x <= size * 0.81 and size * 0.69 <= y <= size * 0.81
                ):
                    put(x, y, fg)
                # mint square
                if size * 0.38 <= x <= size * 0.84 and size * 0.16 <= y <= size * 0.62:
                    put(x, y, accent)
    return dbus.Struct(
        (dbus.Int32(size), dbus.Int32(size), dbus.ByteArray(bytes(buf))),
        signature="iiay",
    )


def _icon_pixmap(recording):
    return dbus.Array([_argb_icon(recording, 32)], signature="(iiay)")


class _DBusMenu(dbus.service.Object):
    def __init__(self, bus, path, items, on_click, state):
        super().__init__(bus, path)
        self._items = list(items)
        self._on_click = on_click
        self._state = state
        self._revision = 1
        self._id_to_key = {}
        self._build_map()

    def _build_map(self):
        self._id_to_key.clear()
        for idx, item in enumerate(self._items, start=1):
            if item is not None:
                self._id_to_key[idx] = item[0]

    def _item_props(self, item_id):
        if item_id == 0:
            return dbus.Dictionary({"children-display": dbus.String("submenu")}, signature="sv")
        item = self._items[item_id - 1]
        if item is None:
            return dbus.Dictionary({"type": dbus.String("separator")}, signature="sv")
        key, title = item
        recording = self._state["recording"]
        hotkeys = self._state["hotkeys"]
        titles = self._state["titles"]
        label = tr("Stop recording") if key == "record" and recording else titles.get(key, title)
        if key in hotkeys:
            label = f"{label} ({hotkeys[key]})"
        enabled = not (recording and key in ("full", "region", "record_region", "record_sound"))
        return dbus.Dictionary(
            {
                "label": dbus.String(label),
                "enabled": dbus.Boolean(enabled),
                "visible": dbus.Boolean(True),
            },
            signature="sv",
        )

    def _layout_node(self, item_id, depth):
        props = self._item_props(item_id)
        children = []
        if item_id == 0 and depth != 0:
            next_depth = -1 if depth < 0 else depth - 1
            for child_id in range(1, len(self._items) + 1):
                children.append(self._layout_node(child_id, next_depth))
        return dbus.Struct(
            (dbus.Int32(item_id), props, dbus.Array(children, signature="v")),
            signature="ia{sv}av",
        )

    def notify_updated(self):
        self._revision += 1
        self.LayoutUpdated(dbus.UInt32(self._revision), dbus.Int32(0))

    @dbus.service.method(PROPS_IFACE, in_signature="ss", out_signature="v")
    def Get(self, iface, prop):
        return self.GetAll(iface)[prop]

    @dbus.service.method(PROPS_IFACE, in_signature="s", out_signature="a{sv}")
    def GetAll(self, iface):
        if iface == MENU_IFACE:
            return dbus.Dictionary(
                {
                    "Version": dbus.UInt32(3),
                    "TextDirection": dbus.String("ltr"),
                    "Status": dbus.String("normal"),
                },
                signature="sv",
            )
        raise dbus.exceptions.DBusException(f"Unknown interface: {iface}")

    @dbus.service.method(MENU_IFACE, in_signature="iias", out_signature="u(ia{sv}av)")
    def GetLayout(self, parent_id, recursion_depth, property_names):
        return dbus.UInt32(self._revision), self._layout_node(int(parent_id), int(recursion_depth))

    @dbus.service.method(MENU_IFACE, in_signature="aias", out_signature="a(ia{sv})")
    def GetGroupProperties(self, ids, property_names):
        return dbus.Array(
            [(dbus.Int32(i), self._item_props(int(i))) for i in ids],
            signature="(ia{sv})",
        )

    @dbus.service.method(MENU_IFACE, in_signature="is", out_signature="v")
    def GetProperty(self, item_id, name):
        return self._item_props(int(item_id)).get(name, dbus.String(""))

    @dbus.service.method(MENU_IFACE, in_signature="isvu", out_signature="")
    def Event(self, item_id, event_id, data, timestamp):
        if event_id == "clicked":
            key = self._id_to_key.get(int(item_id))
            if key:
                self._on_click(key)

    @dbus.service.method(MENU_IFACE, in_signature="a(isvu)", out_signature="ai")
    def EventGroup(self, events):
        for item_id, event_id, data, timestamp in events:
            self.Event(item_id, event_id, data, timestamp)
        return dbus.Array([], signature="i")

    @dbus.service.method(MENU_IFACE, in_signature="i", out_signature="b")
    def AboutToShow(self, item_id):
        return False

    @dbus.service.method(MENU_IFACE, in_signature="ai", out_signature="aiai")
    def AboutToShowGroup(self, ids):
        return dbus.Array([], signature="i"), dbus.Array([], signature="i")

    @dbus.service.signal(MENU_IFACE, signature="ui")
    def LayoutUpdated(self, revision, parent):
        pass


class _StatusNotifierItem(dbus.service.Object):
    def __init__(self, bus, path, menu_path, on_click, state):
        super().__init__(bus, path)
        self._menu_path = menu_path
        self._on_click = on_click
        self._state = state

    def _props(self):
        recording = self._state["recording"]
        subtitle = tr("Recording…") if recording else ""
        tooltip = dbus.Struct(
            (dbus.String(""), dbus.Array([], signature="(iiay)"), dbus.String("Dumpy"), dbus.String(subtitle)),
            signature="sa(iiay)ss",
        )
        return dbus.Dictionary(
            {
                "Category": dbus.String("ApplicationStatus"),
                "Id": dbus.String("dumpy"),
                "Title": dbus.String("Dumpy"),
                "Status": dbus.String("Active"),
                "IconName": dbus.String(""),
                "IconPixmap": _icon_pixmap(recording),
                "ItemIsMenu": dbus.Boolean(False),
                "Menu": dbus.ObjectPath(self._menu_path),
                "ToolTip": tooltip,
            },
            signature="sv",
        )

    @dbus.service.method(PROPS_IFACE, in_signature="ss", out_signature="v")
    def Get(self, iface, prop):
        return self.GetAll(iface)[prop]

    @dbus.service.method(PROPS_IFACE, in_signature="s", out_signature="a{sv}")
    def GetAll(self, iface):
        if iface == SNI_IFACE:
            return self._props()
        raise dbus.exceptions.DBusException(f"Unknown interface: {iface}")

    @dbus.service.method(PROPS_IFACE, in_signature="ssv", out_signature="")
    def Set(self, iface, prop, value):
        pass

    @dbus.service.method(SNI_IFACE, in_signature="ii", out_signature="")
    def Activate(self, x, y):
        self._on_click("settings")

    @dbus.service.method(SNI_IFACE, in_signature="ii", out_signature="")
    def SecondaryActivate(self, x, y):
        pass

    @dbus.service.method(SNI_IFACE, in_signature="ii", out_signature="")
    def ContextMenu(self, x, y):
        pass

    @dbus.service.method(SNI_IFACE, in_signature="is", out_signature="")
    def Scroll(self, delta, orientation):
        pass

    @dbus.service.signal(SNI_IFACE, signature="")
    def NewIcon(self):
        pass

    @dbus.service.signal(SNI_IFACE, signature="")
    def NewToolTip(self):
        pass

    @dbus.service.signal(SNI_IFACE, signature="s")
    def NewStatus(self, status):
        pass


class MenuBar:
    """Same interface as tray.MenuBar / menubar.MenuBar."""

    def __init__(self, on_click, items):
        self._state = {"recording": False, "hotkeys": {}, "titles": {}}
        self._menu = None
        self._item = None
        self._control = None
        self._bus_name = None
        self._control_bus_name = None
        _write_recording_state(False)

        def setup(bus):
            name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
            self._bus_name = dbus.service.BusName(name, bus)
            self._menu = _DBusMenu(bus, "/MenuBar", items, on_click, self._state)
            self._item = _StatusNotifierItem(bus, "/StatusNotifierItem", "/MenuBar", on_click, self._state)
            watcher = bus.get_object(WATCHER_NAME, WATCHER_PATH)
            dbus.Interface(watcher, WATCHER_NAME).RegisterStatusNotifierItem(name)
            try:
                self._control_bus_name = dbus.service.BusName(CONTROL_NAME, bus)
                self._control = _ControlObject(bus, on_click, self._state)
            except Exception:
                self._control = None

        try:
            dbus_linux.call(setup, wait=True)
        except Exception:
            self._menu = None
            self._item = None

    def set_recording(self, on):
        self._state["recording"] = bool(on)
        _write_recording_state(bool(on))

        def update(_bus):
            if self._item:
                self._item.NewIcon()
                self._item.NewToolTip()
            if self._menu:
                self._menu.notify_updated()

        dbus_linux.call(update)

    def set_title(self, key, title):
        self._state["titles"][key] = title
        dbus_linux.call(lambda _bus: self._menu and self._menu.notify_updated())

    def set_hotkeys(self, combos):
        self._state["hotkeys"] = dict(combos)
        dbus_linux.call(lambda _bus: self._menu and self._menu.notify_updated())

    def close(self):
        _write_recording_state(False)

        def teardown(_bus):
            if self._control:
                self._control.remove_from_connection()
                self._control = None
            if self._item:
                self._item.remove_from_connection()
                self._item = None
            if self._menu:
                self._menu.remove_from_connection()
                self._menu = None
            self._bus_name = None

        try:
            dbus_linux.call(teardown, wait=True)
        except Exception:
            pass
