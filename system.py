"""Globalne skróty klawiszowe i autostart (Windows, macOS)."""
import ctypes
import plistlib
import queue
import sys
import threading
from pathlib import Path

MAC = sys.platform == "darwin"
# jak systemowe ⌘⇧3/4/5 na Macu, tylko z Ctrl
HOTKEYS = {"full": "3", "region": "4", "record": "5"}


if MAC:
    _keep = []  # ctypes nie trzyma referencji do callbacku

    def register_hotkeys(on_press):
        """Woła on_press(klucz). Zwraca klucze, których nie udało się zarejestrować."""
        carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")

        class HotKeyID(ctypes.Structure):
            _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]

        class EventType(ctypes.Structure):
            _fields_ = [("cls", ctypes.c_uint32), ("kind", ctypes.c_uint32)]

        handler_type = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
        carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
        carbon.InstallEventHandler.argtypes = [
            ctypes.c_void_p, handler_type, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        carbon.RegisterEventHotKey.argtypes = [
            ctypes.c_uint32, ctypes.c_uint32, HotKeyID, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
        carbon.GetEventParameter.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_ulong,
            ctypes.c_void_p, ctypes.c_void_p]
        code = lambda s: int.from_bytes(s, "big")
        keys = list(HOTKEYS)

        @handler_type
        def handler(_, event, __):
            pressed = HotKeyID()
            carbon.GetEventParameter(event, code(b"----"), code(b"hkid"), None, ctypes.sizeof(pressed), None,
                                     ctypes.byref(pressed))
            on_press(keys[pressed.id])
            return 0

        target = carbon.GetApplicationEventTarget()
        kind = EventType(code(b"keyb"), 5)  # kEventHotKeyPressed
        _keep.append(handler)
        if carbon.InstallEventHandler(target, handler, 1, ctypes.byref(kind), None, None):
            return keys
        failed = []
        for i, key in enumerate(keys):
            ref = ctypes.c_void_p()
            virtual = {"3": 20, "4": 21, "5": 23}[HOTKEYS[key]]
            if carbon.RegisterEventHotKey(virtual, 0x1000 | 0x200, HotKeyID(code(b"Dmpy"), i), target, 0,
                                          ctypes.byref(ref)):  # controlKey | shiftKey
                failed.append(key)
        return failed

    AGENT = Path.home() / "Library" / "LaunchAgents" / "local.dumpy.plist"

    def _agent():
        bundle = str(Path(sys.executable).parents[2])
        return {"Label": "local.dumpy", "ProgramArguments": ["/usr/bin/open", bundle], "RunAtLoad": True,
                "AssociatedBundleIdentifiers": "local.dumpy"}

    def autostart_enabled():
        try:
            return plistlib.loads(AGENT.read_bytes()) == _agent()  # False także po przeniesieniu aplikacji
        except (OSError, ValueError):
            return False

    def set_autostart(on):
        if on:
            AGENT.parent.mkdir(parents=True, exist_ok=True)
            AGENT.write_bytes(plistlib.dumps(_agent()))
        else:
            AGENT.unlink(missing_ok=True)

else:
    import winreg
    from ctypes import wintypes

    def register_hotkeys(on_press):
        """Woła on_press(klucz). Zwraca klucze, których nie udało się zarejestrować."""
        result = queue.Queue()
        keys = list(HOTKEYS)

        def loop():  # skróty przychodzą do wątku, który je zarejestrował
            user32 = ctypes.windll.user32
            modifiers = 0x2 | 0x4 | 0x4000  # Ctrl, Shift, bez powtarzania przy przytrzymaniu
            result.put([k for i, k in enumerate(keys)
                        if not user32.RegisterHotKey(None, i, modifiers, ord(HOTKEYS[k]))])
            message = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == 0x0312:  # WM_HOTKEY
                    on_press(keys[message.wParam])

        threading.Thread(target=loop, daemon=True).start()
        return result.get()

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
