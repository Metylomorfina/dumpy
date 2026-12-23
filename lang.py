"""Interface language. Texts in the code are in English, PL holds their Polish translations."""
import sys

LANGUAGES = {"pl": "Polski", "en": "English"}
current = "en"

PL = {
    # settings window
    "General": "Ogólne",
    "Format": "Format",
    "Language": "Język",
    "Shortcuts": "Skróty",
    "Record area": "Nagrywaj obszar",
    "Record sound": "Nagrywaj dźwięk",
    "Stop": "Stop",
    "Screenshots": "Zrzuty",
    "Recordings": "Nagrania",
    "vs. PNG": "wobec PNG",
    "vs. raw": "wobec surowego",
    "quality loss": "strata",
    "encoding time": "czas kodowania",
    "Sound": "Dźwięk",
    "computer": "z komputera",
    "microphone": "z mikrofonu",
    "Save to": "Zapis w",
    "Change…": "Zmień…",
    "Where should Dumpy save your files?": "Gdzie Dumpy ma zapisywać pliki?",
    "Screenshots and recordings will go to this folder. You can change it later in the General tab.":
        "Zrzuty i nagrania będą trafiać do tego folderu. Możesz go później zmienić w zakładce Ogólne.",
    "When you close the window, Dumpy keeps running as an icon in the menu bar at the top of the screen.":
        "Po zamknięciu okna Dumpy działa dalej jako ikona w pasku menu na górze ekranu.",
    "When you close the window, Dumpy keeps running as an icon next to the clock.":
        "Po zamknięciu okna Dumpy działa dalej jako ikona przy zegarze.",
    "Use this folder": "Użyj tego folderu",
    "Start at login": "Uruchamiaj po zalogowaniu",
    "Check for updates": "Sprawdź aktualizacje",
    "Drop corner on": "Róg do przeciągania na",
    "main": "główny",
    "Drop files in this corner.": "Upuszczaj pliki w tym rogu.",
    "You can also drag files into the bottom-left corner of the screen.":
        "Pliki możesz też przeciągnąć w lewy dolny róg ekranu.",
    # formats
    "H.264 fast (MKV)": "H.264 szybki (MKV)",
    "H.264 strong (MKV)": "H.264 mocny (MKV)",
    "H.264 compatible (MP4)": "H.264 zgodny (MP4)",
    ", without the graphics card": ", bez karty graficznej",
    "H.264 max (MKV)": "H.264 maks. (MKV)",
    "none": "brak",
    "small": "mała",
    "medium": "średnia",
    "not visible": "niewidoczna",
    # menu and shortcuts
    "Full-screen screenshot": "Zrzut całego ekranu",
    "Area screenshot": "Zrzut obszaru",
    "Record screen": "Nagrywaj ekran",
    "Record sound only": "Nagrywaj sam dźwięk",
    "Stop recording": "Zatrzymaj nagrywanie",
    "Recording": "Nagrywanie",
    "Settings…": "Ustawienia…",
    "Quit Dumpy": "Zakończ Dumpy",
    "Click a shortcut, then press a new one. Esc cancels.\nAdd {} to a shortcut to save without loss, whatever format you chose.":
        "Kliknij skrót, a potem wciśnij nowy. Esc anuluje.\nDodaj {} do skrótu, żeby zapisać bez strat niezależnie od wybranego formatu.",
    ", {} for saving without loss will not work with it": ", {} do zapisu bez strat z nim nie zadziała",
    "Press a new shortcut…": "Wciśnij nowy skrót…",
    "Shortcuts used by another program: {}": "Skróty zajęte przez inny program: {}",
    "{}: add {}": "{}: dodaj {}",
    "Cmd, Ctrl or Option": "Cmd, Ctrl lub Option",
    "Ctrl or Alt": "Ctrl lub Alt",
    "{} is already used in Dumpy": "{} jest już użyty w Dumpy",
    "{} is used by another program": "{} jest zajęty przez inny program",
    # editor
    "Pen": "Pióro",
    "Line": "Linia",
    "Arrow": "Strzałka",
    "Rectangle": "Ramka",
    "Highlighter": "Zakreślacz",
    "Hide": "Ukryj",
    "Select an area. Esc cancels.": "Zaznacz obszar. Esc anuluje.",
    "Text": "Tekst",
    "Color": "Kolor",
    "Undo ({}+Z)": "Cofnij ({}+Z)",
    "Copy ({}+C)": "Kopiuj ({}+C)",
    "Save ({}+S or Enter)": "Zapisz ({}+S lub Enter)",
    "Close (Esc)": "Zamknij (Esc)",
    "Record (Enter)": "Nagrywaj (Enter)",
    # messages
    "Compress": "Kompresuj",
    "Extract sound": "Wyciągnij dźwięk",
    "Remove metadata": "Usuń metadane",
    "Trim": "Przytnij",
    "Cancel": "Anuluj",
    "Save": "Zapisz",
    "Start {}   End {}   Length {}": "Początek {}   Koniec {}   Długość {}",
    "Preparing the preview… {}%": "Przygotowuję podgląd… {}%",
    "Arrow keys move by 0.1 s, with Shift by 1 s.": "Strzałki przesuwają o 0,1 s, z Shiftem o 1 s.",
    "{}: this is not a video": "{}: to nie jest film",
    "Removing metadata, files: {}": "Usuwam metadane, plików: {}",
    "{}: saved without metadata": "{}: zapisano bez metadanych",
    "{}: cannot remove metadata from this file (works with JPG, PNG, WebP, HEIC, AVIF and videos)":
        "{}: nie da się usunąć metadanych z tego pliku (działa z JPG, PNG, WebP, HEIC, AVIF i filmami)",
    "Extracting sound, files: {}": "Wyciągam dźwięk, plików: {}",
    "Saving…": "Zapisuję…",
    "  (saving more…)": "  (zapisuję kolejne…)",
    "Saving failed": "Błąd zapisu",
    "Recording…": "Nagrywam…",
    "Copied to clipboard": "Skopiowano do schowka",
    "Compressing, files: {}": "Kompresuję, plików: {}",
    "{}: would be larger in this format, keeping the original": "{}: w tym formacie byłby większy, zostaje oryginał",
    ", color {}→8 bits": ", kolor {}→8 bitów",
    "{}: {:.2f} MB, no sound ({})": "{}: {:.2f} MB, bez dźwięku ({})",
    "{}: {:.2f} MB, some sound is missing ({})": "{}: {:.2f} MB, brakuje części dźwięku ({})",
    "New version of Dumpy: {}": "Jest nowa wersja Dumpy: {}",
    "Update to {}": "Zaktualizuj do {}",
    "You have the latest version ({})": "Masz najnowszą wersję ({})",
    "Downloading Dumpy {}…": "Pobieram Dumpy {}…",
    # errors
    "Conversion failed, the original stays: {}": "Konwersja nie powiodła się, oryginał zostaje: {}",
    "{}: there is no sound in this file": "{}: w tym pliku nie ma dźwięku",
    "{}: this recording is still being saved, try again in a moment":
        "{}: to nagranie jeszcze się zapisuje, spróbuj za chwilę",
    "Turn on computer sound or the microphone in the settings first.":
        "Najpierw włącz w ustawieniach dźwięk z komputera lub mikrofon.",
    "No sound was recorded.": "Nic się nie nagrało.",
    "This is not a file: {}": "To nie jest plik: {}",
    "{}: a 16-bit, CMYK or multi-page image would lose data, skipping":
        "{}: obraz 16-bitowy, CMYK lub wielostronicowy straciłby dane, pomijam",
    "Could not change the login setting: {}": "Nie udało się zmienić autostartu: {}",
    "Could not take the screenshot: {}": "Nie udało się zrobić zrzutu: {}",
    "Could not copy, saving to a file instead: {}": "Nie udało się skopiować, zapisuję do pliku: {}",
    "Could not start recording: {}": "Nie udało się zacząć nagrywania: {}",
    "Recording did not start (check the screen recording permission).":
        "Nagrywanie nie wystartowało (sprawdź uprawnienia do ekranu).",
    "the clipboard rejected the image": "schowek odrzucił obraz",
    "the clipboard is busy": "schowek jest zajęty",
    "not enough memory for the clipboard": "brak pamięci na schowek",
    "no microphone found": "nie ma mikrofonu",
    "no speakers or headphones found": "nie ma głośników ani słuchawek",
    "no permission to use the microphone": "brak zgody na mikrofon",
    "Dumpy has no permission to use the microphone. Turn it on in System Settings → Privacy & Security → Microphone.":
        "Dumpy nie ma zgody na mikrofon. Włącz ją w Ustawieniach systemowych → Prywatność i ochrona → Mikrofon.",
    "Cannot connect to GitHub: {}": "Brak połączenia z GitHubem: {}",
    "The update has a different signature than this version of Dumpy, so it was not installed.":
        "Aktualizacja ma inny podpis niż ta wersja Dumpy, więc jej nie instaluję.",
    "Dumpy cannot write to its own folder, move it somewhere else: {}":
        "Dumpy nie może zapisywać w swoim folderze, przenieś je w inne miejsce: {}",
    "The downloaded update is damaged, try again.": "Pobrana aktualizacja jest uszkodzona, spróbuj ponownie.",
    "The update package is incomplete.": "Paczka z aktualizacją jest niepełna.",
    # batch compression window
    "Compress files…": "Kompresuj pliki…",
    "Compress files": "Kompresuj pliki",
    "Add files…": "Dodaj pliki…",
    "Add folder…": "Dodaj folder…",
    "Clear": "Wyczyść",
    "Include subfolders": "Uwzględnij podfoldery",
    "Images": "Obrazy",
    "Videos": "Filmy",
    "Images and videos": "Obrazy i filmy",
    "All files": "Wszystkie pliki",
    "Close": "Zamknij",
    "lossless": "bez strat",
    "loss: {}": "strata: {}",
    "time {}": "czas {}",
    "Choose files or a folder to compress.": "Wybierz pliki lub folder do kompresji.",
    "No supported files selected.": "Nie wybrano obsługiwanych plików.",
    "Ready to compress.": "Gotowe do kompresji.",
    "Files: {} ({} images, {} videos) — {}": "Plików: {} (obrazy: {}, filmy: {}) — {}",
    "Stopping…": "Zatrzymuję…",
    "stopped": "zatrzymano",
    "Compressing {}/{}: {}": "Kompresuję {}/{}: {}",
    "Compressing {}/{}: {} ({}%)": "Kompresuję {}/{}: {} ({}%)",
    "Stopped after {}/{} files ({} compressed).": "Zatrzymano po {}/{} plikach (skompresowano: {}).",
    "Done: {} compressed": "Gotowe: skompresowano {}",
    "{} skipped": "pominięto {}",
    "{} failed": "błędy: {}",
    # custom video presets
    "Custom…": "Własne…",
    "Custom": "Własne",
    "Custom settings…": "Własne ustawienia…",
    "Codec": "Kodek",
    "Encoder": "Koder",
    "Quality": "Jakość",
    "Bitrate": "Bitrate",
    "(lower = better quality)": "(mniej = lepsza jakość)",
    "Container": "Kontener",
    "Keep subtitles": "Zachowaj napisy",
    "AAC 256k": "AAC 256k",
    "Opus 192k (MKV)": "Opus 192k (MKV)",
    "Copy original": "Kopiuj oryginał",
    "No sound": "Bez dźwięku",
    "Preset name": "Nazwa presetu",
    "Save preset": "Zapisz preset",
    "Delete": "Usuń",
    "Saved preset: {}": "Zapisano preset: {}",
    "Deleted preset: {}": "Usunięto preset: {}",
    "Saved presets": "Zapisane presety",
    "WebP (lossless)": "WebP (bez strat)",
    "AVIF (smallest files)": "AVIF (najmniejsze pliki)",
    "Estimate: {}": "Szacunkowo: {}",
    # Linux
    "install wl-clipboard (wl-copy) or xclip to copy images":
        "zainstaluj wl-clipboard (wl-copy) lub xclip, aby kopiować obrazy",
    "parec not found (install pipewire-pulse or pulseaudio-utils)":
        "nie znaleziono parec (zainstaluj pipewire-pulse lub pulseaudio-utils)",
    "Screen recording on Wayland requires xdg-desktop-portal ScreenCast (not wired up yet).":
        "Nagrywanie ekranu na Waylandzie wymaga xdg-desktop-portal ScreenCast (jeszcze niepodłączone).",
    "Screen recording cancelled.": "Nagrywanie ekranu anulowane.",
    "No screen stream returned by the portal.": "Portal nie zwrócił strumienia ekranu.",
    "The portal did not report the screen resolution.": "Portal nie podał rozdzielczości ekranu.",
    "Could not start ScreenCast session.": "Nie udało się uruchomić sesji ScreenCast.",
    "Timed out waiting for screen recording permission.": "Przekroczono czas oczekiwania na zgodę na nagrywanie ekranu.",
    "gst-launch-1.0 not found (install gstreamer and gst-plugin-pipewire).":
        "Nie znaleziono gst-launch-1.0 (zainstaluj gstreamer i gst-plugin-pipewire).",
}


def tr(text):
    return PL[text] if current == "pl" else text


def tr_option(text):
    """Part of a format name; numbers and proper names have no translations."""
    return PL.get(text, text).replace("approx. ", "ok. ").replace(" to ", " do ") if current == "pl" else text


def system_language():
    if sys.platform == "darwin":
        from Foundation import NSLocale
        return "pl" if NSLocale.preferredLanguages()[0].startswith("pl") else "en"
    if sys.platform.startswith("linux"):
        import os
        for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
            val = os.environ.get(var, "")
            if val:
                return "pl" if val.lower().startswith("pl") else "en"
        return "en"
    import ctypes
    return "pl" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x15 else "en"
