"""Single shared D-Bus SessionBus + GLib MainLoop thread for Linux (tray icon + global shortcuts)."""
import threading

import dbus
import dbus.mainloop.glib
from gi.repository import GLib

_lock = threading.Lock()
_bus = None
_loop = None
_thread = None
_ready = threading.Event()


def _run():
    global _bus, _loop
    try:
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        _bus = dbus.SessionBus()
        _loop = GLib.MainLoop()
    except Exception:
        _bus = None
        _loop = None
        _ready.set()
        return
    GLib.idle_add(lambda: (_ready.set(), False)[1])
    _loop.run()


def ensure():
    """Starts the shared D-Bus/GLib loop once and returns (bus, loop) or (None, None)."""
    global _thread
    with _lock:
        if _thread is None:
            _ready.clear()
            _thread = threading.Thread(target=_run, name="dumpy-dbus", daemon=True)
            _thread.start()
    _ready.wait(timeout=3)
    return _bus, _loop


def call(fn, wait=False):
    """Schedules fn(bus) on the shared GLib/D-Bus thread."""
    bus, loop = ensure()
    if bus is None or loop is None or not loop.is_running():
        return None
    if threading.current_thread() is _thread:
        return fn(bus)
    if not wait:
        GLib.idle_add(lambda: (fn(bus), False)[1])
        return None
    done = threading.Event()
    box = {}

    def run():
        try:
            box["result"] = fn(bus)
        except Exception as e:
            box["error"] = e
        finally:
            done.set()
        return False

    GLib.idle_add(run)
    done.wait(timeout=3)
    if "error" in box:
        raise box["error"]
    return box.get("result")
