"""Global shortcuts on Linux Wayland via org.freedesktop.portal.GlobalShortcuts (D-Bus + GLib)."""
import os
import sys
import threading
import uuid
from pathlib import Path

import dbus

import dbus_linux

APP_ID = "local.dumpy"
PORTAL_BUS = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
PORTAL_IFACE = "org.freedesktop.portal.GlobalShortcuts"
REGISTRY_IFACE = "org.freedesktop.host.portal.Registry"
REQUEST_IFACE = "org.freedesktop.portal.Request"
SESSION_IFACE = "org.freedesktop.portal.Session"

LABELS = {
    "full": "Full-screen screenshot",
    "region": "Area screenshot",
    "record": "Record screen",
    "record_region": "Record area",
    "record_sound": "Record sound only",
    "full_lossless": "Full-screen screenshot (lossless)",
    "region_lossless": "Area screenshot (lossless)",
    "record_lossless": "Record screen (lossless)",
    "record_region_lossless": "Record area (lossless)",
}


def to_xdg_trigger(combo):
    """Converts Dumpy combo like 'Ctrl+Shift+3' to XDG trigger 'CTRL+SHIFT+3'."""
    parts = combo.split("+")
    mapping = {"Ctrl": "CTRL", "Alt": "ALT", "Shift": "SHIFT", "Cmd": "LOGO", "Option": "ALT"}
    return "+".join(mapping.get(p, p) for p in parts)


def _ensure_desktop_file():
    desktop = Path.home() / ".local" / "share" / "applications" / f"{APP_ID}.desktop"
    if desktop.exists():
        return
    try:
        script = Path(__file__).resolve().parent / "app.py"
        exec_cmd = f'"{sys.executable}"' if getattr(sys, "frozen", False) else f'"{sys.executable}" "{script}"'
        icon = Path(__file__).resolve().parent / "logo" / "dumpy.png"
        desktop.parent.mkdir(parents=True, exist_ok=True)
        desktop.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Dumpy\n"
            f"Exec={exec_cmd}\n"
            f"Icon={icon}\n"
            "Terminal=false\n"
            "Categories=Utility;\n",
            "utf-8",
        )
    except OSError:
        pass


class Hotkeys:
    """Registers global shortcuts through xdg-desktop-portal GlobalShortcuts."""

    def __init__(self, on_press):
        self.on_press = on_press
        self._bus = None
        self._portal = None
        self._session_path = None
        self._combos = {}
        self._lock = threading.Lock()
        _ensure_desktop_file()

        def setup(bus):
            self._bus = bus
            obj = bus.get_object(PORTAL_BUS, PORTAL_PATH)
            try:
                dbus.Interface(obj, REGISTRY_IFACE).Register(
                    dbus.String(APP_ID), dbus.Dictionary({}, signature="sv")
                )
            except Exception:
                pass
            self._portal = dbus.Interface(obj, PORTAL_IFACE)
            bus.add_signal_receiver(
                self._on_activated,
                signal_name="Activated",
                dbus_interface=PORTAL_IFACE,
                bus_name=PORTAL_BUS,
                path=PORTAL_PATH,
            )

        try:
            dbus_linux.call(setup, wait=True)
        except Exception:
            self._portal = None

    def _token(self, prefix):
        return f"dumpy_{prefix}_{os.getpid()}_{uuid.uuid4().hex[:8]}"

    def _on_activated(self, session_handle, shortcut_id, timestamp, options):
        if str(session_handle) == str(self._session_path):
            self.on_press(str(shortcut_id))

    def _wait_request(self, req_path, callback):
        def handler(code, results):
            callback(int(code), results)

        sig = self._bus.add_signal_receiver(
            handler,
            signal_name="Response",
            dbus_interface=REQUEST_IFACE,
            bus_name=PORTAL_BUS,
            path=str(req_path),
        )
        return sig

    def _close_session(self):
        if self._session_path and self._bus:
            try:
                sess = self._bus.get_object(PORTAL_BUS, self._session_path)
                dbus.Interface(sess, SESSION_IFACE).Close()
            except Exception:
                pass
        self._session_path = None

    def _bind(self, combos):
        self._close_session()
        if not combos or not self._portal:
            return
        session_token = self._token("sess")
        req_token = self._token("req")
        sender = self._bus.get_unique_name()[1:].replace(".", "_")
        req_path = f"/org/freedesktop/portal/desktop/request/{sender}/{req_token}"
        options = dbus.Dictionary(
            {
                "handle_token": dbus.String(req_token),
                "session_handle_token": dbus.String(session_token),
            },
            signature="sv",
        )

        def on_created(code, results):
            if code != 0:
                return
            sess_path = str(results.get("session_handle", ""))
            if not sess_path:
                return
            self._session_path = sess_path
            shortcuts = dbus.Array(
                [
                    dbus.Struct(
                        (
                            dbus.String(action),
                            dbus.Dictionary(
                                {
                                    "description": dbus.String(LABELS.get(action, action)),
                                    "preferred_trigger": dbus.String(to_xdg_trigger(combo)),
                                },
                                signature="sv",
                            ),
                        ),
                        signature="sa{sv}",
                    )
                    for action, combo in combos.items()
                ],
                signature="(sa{sv})",
            )
            bind_opts = dbus.Dictionary({"handle_token": dbus.String(self._token("bind"))}, signature="sv")
            try:
                self._portal.BindShortcuts(dbus.ObjectPath(sess_path), shortcuts, "", bind_opts)
            except Exception:
                pass

        self._wait_request(req_path, on_created)
        try:
            self._portal.CreateSession(options)
        except Exception:
            return

    def set(self, combos):
        """Replaces registered shortcuts asynchronously via xdg-desktop-portal."""
        with self._lock:
            self._combos = dict(combos)
        if not self._portal:
            return list(combos)
        dbus_linux.call(lambda _bus: self._bind(dict(combos)))
        return []
