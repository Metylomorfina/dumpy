"""Icon with a menu next to the clock (Windows, Linux). Same interface as menubar.MenuBar on macOS."""
import sys

if sys.platform.startswith("linux"):
    from tray_linux import MenuBar  # noqa: F401
else:
    try:
        import pystray
    except ImportError:
        pystray = None
    from PIL import Image, ImageDraw

    from lang import tr


    def draw_icon(recording):
        im = Image.new("RGBA", (64, 64))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, 63, 63), 14, fill="#c62828" if recording else "#0d3b3e")
        if recording:
            d.rectangle((20, 20, 43, 43), fill="white")
        else:
            d.line((14, 14, 14, 50, 50, 50), fill="white", width=8, joint="curve")
            d.rounded_rectangle((24, 10, 54, 40), 5, fill="#25e2a8")
        return im


    class MenuBar:
        def __init__(self, on_click, items):
            self.recording = False
            self.hotkeys = {}
            self.titles = {}

            def entry(key, title):
                def text(_):
                    label = tr("Stop recording") if key == "record" and self.recording else self.titles.get(key, title)
                    return label + ("\t" + self.hotkeys[key] if key in self.hotkeys else "")

                return pystray.MenuItem(
                    text, lambda: on_click(key), default=key == "settings",  # default item = clicking the icon
                    enabled=lambda _: not (self.recording and key in
                                           ("full", "region", "record_region", "record_sound")))

            if pystray is None:
                self.icon = None
                return
            self.icon = pystray.Icon("Dumpy", draw_icon(False), "Dumpy", pystray.Menu(
                *(pystray.Menu.SEPARATOR if i is None else entry(*i) for i in items)))
            try:
                self.icon.run_detached()
            except Exception:
                self.icon = None

        def set_recording(self, on):
            self.recording = on
            if self.icon:
                self.icon.icon = draw_icon(on)
                self.icon.update_menu()

        def set_title(self, key, title):
            self.titles[key] = title
            if self.icon:
                self.icon.update_menu()

        def set_hotkeys(self, combos):
            self.hotkeys = combos
            if self.icon:
                self.icon.update_menu()

        def close(self):
            if self.icon:
                self.icon.stop()
