# Dumpy

Zrzuty i nagrania ekranu zapisywane od razu w oszczędnym formacie. Windows i macOS, Python 3.10+.

    python -m venv .venv
    .venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip
    .venv/bin/python app.py                       # Windows: .venv\Scripts\python

Plik (obraz lub film) przeciągnięty w lewy dolny róg głównego ekranu zostanie skompresowany formatem
wybranym w oknie i zapisany w wybranym folderze. Aplikacja musi być włączona, może być zminimalizowana.
Oryginał zostaje; jeśli wynik byłby większy od niego, nie jest zapisywany.
Wyjątek: HEIC (zdjęcia z iPhone'a) zapisuje się zawsze, także gdy wyjdzie większy.

Skróty globalne: Ctrl+Shift+3 cały ekran, Ctrl+Shift+4 obszar, Ctrl+Shift+5 start/stop nagrywania.
Można je zmienić w Ustawieniach, w zakładce Skróty.

Test: `python test_app.py`

Samodzielna aplikacja (budować osobno na każdym systemie, wymaga `pip install pyinstaller`):

    ./build_mac.sh
    pyinstaller --windowed --name Dumpy --icon logo/dumpy.png --collect-all imageio_ffmpeg --collect-all pillow_heif --collect-all tkinterdnd2 app.py     # Windows

Aplikacja działa z ikony w górnym pasku (macOS) lub przy zegarze (Windows).

macOS: za pierwszym razem trzeba zezwolić na nagrywanie ekranu (Ustawienia → Prywatność i ochrona).
Bez zgody na obrazie widać samą tapetę.
