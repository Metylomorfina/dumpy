"""Global hotkeys, clipboard and autostart (Windows, macOS, Linux)."""
import ctypes
import io
import os
import plistlib
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from lang import tr

MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
# like the system's ⌘⇧3/4/5 on a Mac, but with Ctrl
DEFAULT_HOTKEYS = {"full": "Ctrl+Shift+3", "region": "Ctrl+Shift+4", "record": "Ctrl+Shift+5",
                   "record_region": "Ctrl+Shift+6", "record_sound": "Ctrl+Shift+9"}
ALT = "Option" if MAC else "Alt"

# MODIFIERS: name -> (bit in Tk's event.state, bit in the system API); KEYS: name -> system key code
if MAC:
    MODIFIERS = {"Cmd": (8, 0x100), "Ctrl": (4, 0x1000), "Option": (16, 0x800), "Shift": (1, 0x200)}
    KEYS = dict(zip("ASDFHGZXCV", range(10))) | dict(zip("BQWERYT123465", range(11, 24))) | {
        "9": 25, "7": 26, "8": 28, "0": 29, "O": 31, "U": 32, "I": 34, "P": 35, "L": 37, "J": 38, "K": 40,
        "N": 45, "M": 46, "F1": 122, "F2": 120, "F3": 99, "F4": 118, "F5": 96, "F6": 97, "F7": 98, "F8": 100,
        "F9": 101, "F10": 109, "F11": 103, "F12": 111}
elif LINUX:
    MODIFIERS = {"Ctrl": (4, 0x2), "Alt": (8, 0x1), "Shift": (1, 0x4)}
    # Standard X11/XWayland evdev+8 keycodes so Shift+3 is still "3" regardless of layout symbols
    KEYS = (dict(zip("1234567890", range(10, 20)))
            | dict(zip("QWERTYUIOP", range(24, 34)))
            | dict(zip("ASDFGHJKL", range(38, 47)))
            | dict(zip("ZXCVBNM", range(52, 59)))
            | {f"F{i}": 66 + i for i in range(1, 11)}
            | {"F11": 95, "F12": 96})
else:
    MODIFIERS = {"Ctrl": (4, 0x2), "Alt": (0x20000, 0x1), "Shift": (1, 0x4)}
    KEYS = {c: ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"} | {f"F{i}": 0x6F + i for i in range(1, 13)}


def valid_combo(combo):
    """A letter alone or Shift+letter would take over normal typing, so they need another modifier."""
    if not isinstance(combo, str):
        return False
    *modifiers, key = combo.split("+")
    return (key in KEYS and len(set(modifiers)) == len(modifiers) and set(modifiers) <= set(MODIFIERS)
            and (len(key) > 1 or bool(set(modifiers) - {"Shift"})))


def with_lossless(combos):
    """Adds the actions without loss: the same shortcuts with ALT. Sound is always lossless, so it has none.

    Only F keys, and digits with Shift, because Ctrl+Alt with other keys types characters such as ę on Windows.
    """
    found = dict(combos)
    for action, combo in combos.items():
        *modifiers, key = combo.split("+")
        more = "+".join([m for m in MODIFIERS if m in (*modifiers, ALT)] + [key])
        if (action != "record_sound" and ALT not in modifiers and more not in combos.values()
                and (len(key) > 1 or key.isdigit() and "Shift" in modifiers)):
            found[action + "_lossless"] = more
    return found


def combo_from_event(event):
    """Shortcut from a Tk <KeyPress> event; None for modifiers alone and unsupported keys."""
    code = event.keycode >> 24 & 0xFF if MAC else event.keycode  # physical code, Shift+3 is still "3"
    if event.keysym.startswith(("Shift", "Control", "Alt", "Meta", "Super", "Option", "Command", "Caps")):
        return None
    for key, value in KEYS.items():
        if value == code:
            return "+".join([name for name, (bit, _) in MODIFIERS.items() if event.state & bit] + [key])
    return None


def _native(combo):
    *modifiers, key = combo.split("+")
    return sum(MODIFIERS[m][1] for m in modifiers), KEYS[key]


if MAC:
    class HotKeyID(ctypes.Structure):
        _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]

    class EventType(ctypes.Structure):
        _fields_ = [("cls", ctypes.c_uint32), ("kind", ctypes.c_uint32)]

    HANDLER = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)

    def _code(text):
        return int.from_bytes(text, "big")

    class Hotkeys:
        def __init__(self, on_press):
            self.carbon = c = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
            c.GetApplicationEventTarget.restype = ctypes.c_void_p
            c.InstallEventHandler.argtypes = [
                ctypes.c_void_p, HANDLER, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
            c.RegisterEventHotKey.argtypes = [
                ctypes.c_uint32, ctypes.c_uint32, HotKeyID, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
            c.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
            c.GetEventParameter.argtypes = [
                ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_ulong,
                ctypes.c_void_p, ctypes.c_void_p]
            self.keys, self.refs = [], []

            def handler(_, event, __):
                pressed = HotKeyID()
                c.GetEventParameter(event, _code(b"----"), _code(b"hkid"), None, ctypes.sizeof(pressed), None,
                                    ctypes.byref(pressed))
                if pressed.id < len(self.keys):
                    on_press(self.keys[pressed.id])
                return 0

            self.handler = HANDLER(handler)  # ctypes does not keep a reference to the callback
            self.target = c.GetApplicationEventTarget()
            kind = EventType(_code(b"keyb"), 5)  # kEventHotKeyPressed
            c.InstallEventHandler(self.target, self.handler, 1, ctypes.byref(kind), None, None)

        def set(self, combos):
            """Replaces all hotkeys. Returns the keys that could not be registered."""
            for ref in self.refs:
                self.carbon.UnregisterEventHotKey(ref)
            self.keys, self.refs, failed = list(combos), [], []
            for i, key in enumerate(self.keys):
                modifiers, code = _native(combos[key])
                ref = ctypes.c_void_p()
                if self.carbon.RegisterEventHotKey(code, modifiers, HotKeyID(_code(b"Dmpy"), i), self.target, 0,
                                                   ctypes.byref(ref)):
                    failed.append(key)
                else:
                    self.refs.append(ref)
            return failed

    def copy_image(im):
        from AppKit import NSData, NSPasteboard
        png = io.BytesIO()
        im.save(png, "PNG", compress_level=1, icc_profile=im.info.get("icc_profile"))
        data = png.getvalue()
        board = NSPasteboard.generalPasteboard()
        board.clearContents()
        if not board.setData_forType_(NSData.dataWithBytes_length_(data, len(data)), "public.png"):
            raise OSError(tr("the clipboard rejected the image"))

    AGENT = Path.home() / "Library" / "LaunchAgents" / "local.dumpy.plist"

    def _agent():
        bundle = str(Path(sys.executable).parents[2])
        return {"Label": "local.dumpy", "ProgramArguments": ["/usr/bin/open", bundle], "RunAtLoad": True,
                "AssociatedBundleIdentifiers": "local.dumpy"}

    def autostart_enabled():
        try:
            return plistlib.loads(AGENT.read_bytes()) == _agent()  # also False after the app was moved
        except (OSError, ValueError):
            return False

    def set_autostart(on):
        if on:
            AGENT.parent.mkdir(parents=True, exist_ok=True)
            AGENT.write_bytes(plistlib.dumps(_agent()))
        else:
            AGENT.unlink(missing_ok=True)

elif LINUX:
    from hotkeys_linux import Hotkeys  # noqa: F401
    _SINGLE_SOCKET = None

    def copy_image(im):
        png = io.BytesIO()
        im.save(png, "PNG", compress_level=1, icc_profile=im.info.get("icc_profile"))
        data = png.getvalue()
        if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
            cmd = ["wl-copy", "--type", "image/png"]
        elif shutil.which("xclip"):
            cmd = ["xclip", "-selection", "clipboard", "-t", "image/png"]
        else:
            raise OSError(tr("install wl-clipboard (wl-copy) or xclip to copy images"))
        r = subprocess.run(cmd, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if r.returncode:
            raise OSError(r.stderr.decode(errors="replace").strip() or tr("the clipboard rejected the image"))

    def monitors():
        """(name, (x0, y0, x1, y1) in pixels) of every monitor, the main one first."""
        if shutil.which("kscreen-doctor"):
            out = subprocess.run(["kscreen-doctor", "-o"], capture_output=True, text=True, errors="replace").stdout
            clean = re.sub(r"\x1b\[[0-9;]*m", "", out)
            found = []
            name, geom, priority = None, None, 99
            for line in clean.splitlines():
                m_out = re.match(r"Output:\s+\d+\s+(\S+)", line)
                if m_out:
                    if name and geom:
                        found.append((priority, name, geom))
                    name, geom, priority = m_out[1], None, 99
                elif "Geometry:" in line:
                    m_g = re.search(r"Geometry:\s*(-?\d+),(-?\d+)\s+(\d+)x(\d+)", line)
                    if m_g:
                        x, y, w, h = map(int, m_g.groups())
                        geom = (x, y, x + w, y + h)
                elif "priority " in line:
                    m_p = re.search(r"priority\s+(\d+)", line)
                    if m_p:
                        priority = int(m_p[1])
            if name and geom:
                found.append((priority, name, geom))
            if found:
                return [(n, g) for _, n, g in sorted(found)]
        return []

    def single_instance(on_second_start):
        """False if Dumpy is already running; that copy then gets on_second_start."""
        global _SINGLE_SOCKET
        sock_path = Path(tempfile.gettempdir()) / f"dumpy-{os.getuid()}.sock"
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.connect(str(sock_path))
            client.sendall(b"show")
            client.close()
            return False
        except OSError:
            client.close()
        sock_path.unlink(missing_ok=True)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(sock_path))
        server.listen(1)
        _SINGLE_SOCKET = server

        def wait():
            while True:
                try:
                    conn, _ = server.accept()
                    conn.close()
                    on_second_start()
                except OSError:
                    break

        threading.Thread(target=wait, daemon=True).start()
        return True

    AUTOSTART = Path.home() / ".config" / "autostart" / "dumpy.desktop"

    def _desktop_entry():
        script = Path(__file__).resolve().parent / "app.py"
        exec_cmd = f'"{sys.executable}"' if getattr(sys, "frozen", False) else f'"{sys.executable}" "{script}"'
        return (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Dumpy\n"
            f"Exec={exec_cmd}\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n"
        )

    def autostart_enabled():
        try:
            return AUTOSTART.read_text("utf-8") == _desktop_entry()
        except OSError:
            return False

    def set_autostart(on):
        if on:
            AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
            AUTOSTART.write_text(_desktop_entry(), "utf-8")
        else:
            AUTOSTART.unlink(missing_ok=True)

else:
    import winreg
    from ctypes import wintypes

    class Hotkeys:
        """Windows ties hotkeys to a thread, so registering and receiving happen in one separate thread."""

        def __init__(self, on_press):
            self.on_press = on_press
            self.requests, self.replies = queue.Queue(), queue.Queue()
            threading.Thread(target=self._loop, daemon=True).start()
            self.thread_id = self.replies.get()

        def set(self, combos):
            """Replaces all hotkeys. Returns the keys that could not be registered."""
            self.requests.put(combos)
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x8000, 0, 0)  # WM_APP
            return self.replies.get()

        def _loop(self):
            user32 = ctypes.windll.user32
            message = wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # creates the thread's message queue
            self.replies.put(ctypes.windll.kernel32.GetCurrentThreadId())
            keys = []
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == 0x0312 and message.wParam < len(keys):  # WM_HOTKEY
                    self.on_press(keys[message.wParam])
                elif message.message == 0x8000:
                    for i in range(len(keys)):
                        user32.UnregisterHotKey(None, i)
                    combos = self.requests.get()
                    keys, failed = list(combos), []
                    for i, key in enumerate(keys):
                        modifiers, code = _native(combos[key])
                        # 0x4000: no repeating while held down
                        if not user32.RegisterHotKey(None, i, modifiers | 0x4000, code):
                            failed.append(key)
                    self.replies.put(failed)

    def copy_image(im):
        bmp = io.BytesIO()
        im.convert("RGB").save(bmp, "BMP")
        data = bmp.getvalue()[14:]  # CF_DIB is a BMP without the file header
        user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        kernel32.GlobalAlloc.argtypes, kernel32.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], ctypes.c_void_p
        kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [ctypes.c_void_p], ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.SetClipboardData.argtypes, user32.SetClipboardData.restype = [wintypes.UINT, ctypes.c_void_p], ctypes.c_void_p
        memory = kernel32.GlobalAlloc(2, len(data))  # GMEM_MOVEABLE
        if not memory:
            raise OSError(tr("not enough memory for the clipboard"))
        ctypes.memmove(kernel32.GlobalLock(memory), data, len(data))
        kernel32.GlobalUnlock(memory)
        for _ in range(10):  # the clipboard can be briefly held by another program
            if user32.OpenClipboard(None):
                break
            time.sleep(0.05)
        else:
            kernel32.GlobalFree(memory)
            raise OSError(tr("the clipboard is busy"))
        user32.EmptyClipboard()
        done = user32.SetClipboardData(8, memory)  # from now on the system owns the memory
        user32.CloseClipboard()
        if not done:
            kernel32.GlobalFree(memory)
            raise OSError(tr("the clipboard rejected the image"))

    class MonitorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("rect", wintypes.RECT), ("work", wintypes.RECT),
                    ("flags", wintypes.DWORD), ("device", wintypes.WCHAR * 32)]

    def monitors():
        """(name, (x0, y0, x1, y1) in pixels) of every monitor, the main one first."""
        user32 = ctypes.WinDLL("user32")
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        def add(monitor, *_):
            info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
            if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                r = info.rect
                name = info.device.replace("\\\\.\\DISPLAY", "Monitor ")
                found.append((not info.flags & 1, name, (r.left, r.top, r.right, r.bottom)))  # 1: the main one
            return True

        user32.EnumDisplayMonitors(None, None, add, 0)
        return [monitor for _, *monitor in sorted(found)]

    def single_instance(on_second_start):
        """False if Dumpy is already running; that copy then gets on_second_start."""
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateEventW.restype = wintypes.HANDLE
        kernel32.SetEvent.argtypes = [wintypes.HANDLE]
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        event = kernel32.CreateEventW(None, False, False, "Local\\DumpyShowSettings")
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            kernel32.SetEvent(event)
            return False

        def wait():
            while kernel32.WaitForSingleObject(event, 0xFFFFFFFF) == 0:
                on_second_start()

        threading.Thread(target=wait, daemon=True).start()
        return True

    RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"

    def autostart_enabled():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
                return winreg.QueryValueEx(key, "Dumpy")[0] == f'"{sys.executable}"'
        except OSError:
            return False

    def set_autostart(on):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            if on:
                winreg.SetValueEx(key, "Dumpy", 0, winreg.REG_SZ, f'"{sys.executable}"')
            elif autostart_enabled():
                winreg.DeleteValue(key, "Dumpy")
