<p align="center"><img src="logo/dumpy.png" width="128" alt="Logo Dumpy"></p>
<h1 align="center">Dumpy</h1>
<p align="center">Zrzuty i nagrania ekranu, które od razu zajmują mało miejsca.<br>macOS i Windows.</p>
<p align="center"><a href="https://github.com/Metylomorfina/dumpy/releases/latest"><b>Pobierz najnowszą wersję</b></a></p>

![Okno ustawień, menu i panel w rogu ekranu](docs/dumpy.png)

> **In English:** Dumpy is a small tray/menu bar app for macOS and Windows. It takes screenshots and screen
> recordings and saves them straight to space-efficient formats: lossless WebP or AVIF for images, lossless H.264/VP9
> or AV1 for video. Drag any image or video into the bottom-left corner of the screen to compress it.
> The interface is in Polish.

## Co potrafi

- **Zrzut całego ekranu lub obszaru**, zapisany od razu jako bezstratny WebP albo AVIF.
- **Nagrywanie ekranu** z bezstratną kompresją w tle.
- **Kompresja plików przez róg ekranu:** przeciągnij obraz lub film w lewy dolny róg i upuść. Obsługuje też HEIC z iPhone'a.
- **Przewidywany rozmiar i strata jakości** widoczne przy każdym formacie, zanim go wybierzesz.
- **Skróty klawiszowe** działające w każdym programie, do zmiany w ustawieniach.
- **Działa z ikony** w górnym pasku (macOS) lub przy zegarze (Windows). Bez konta i bez wysyłania czegokolwiek do sieci.

## Instalacja

Pobierz paczkę z [wydań](https://github.com/Metylomorfina/dumpy/releases/latest). Aplikacja nie ma płatnego podpisu
Apple ani Microsoftu, więc system ostrzeże przy pierwszym uruchomieniu.

**macOS** (zbudowane na Macu z procesorem Intel; na Apple Silicon wymaga Rosetty i nie było tam sprawdzane)
1. Rozpakuj `Dumpy-macOS-Intel.zip` i przenieś `Dumpy.app` do Aplikacji.
2. Spróbuj uruchomić, a potem wejdź w Ustawienia systemowe → Prywatność i ochrona i kliknij „Otwórz mimo to”.
3. Przy pierwszym zrzucie zezwól na nagrywanie ekranu i uruchom Dumpy ponownie. Bez tej zgody na zrzutach widać samą tapetę.

**Windows 10/11, 64-bit**
1. Rozpakuj **cały** `Dumpy-Windows.zip` i uruchom `Dumpy.exe`.
2. Jeśli pojawi się ostrzeżenie, kliknij „Więcej informacji” → „Uruchom mimo to”.
3. Ikona może być schowana pod strzałką `^` obok zegara.

## Skróty

| Skrót | Działanie |
|---|---|
| Ctrl+Shift+3 | zrzut całego ekranu |
| Ctrl+Shift+4 | zrzut obszaru |
| Ctrl+Shift+5 | start i stop nagrywania |

Zmienisz je w Ustawieniach, w zakładce „Skróty”.

<img src="docs/skroty.png" width="640" alt="Zakładka Skróty">

## Formaty

Wartości to pomiary z kilku próbek z ekranu 4096×2560. Przy innej treści wyniki będą inne.

| Zrzuty | Rozmiar wobec PNG | Strata |
|---|---|---|
| **WebP** (domyślny) | ok. −45 do −65% | brak |
| AVIF 95 | ok. −80 do −90% | niewidoczna |
| AVIF 80 | ok. −90 do −99% | mała |

| Nagrania | Rozmiar wobec surowego zapisu | Strata | Czas kodowania |
|---|---|---|---|
| **H.264 szybki** (domyślny) | ok. −75% | brak | 1–2× długość nagrania |
| H.264 mocny | ok. −80 do −85% | brak | 2–4× |
| H.264 maks. | ok. −90% | brak | 4–7× |
| VP9 (WebM) | ok. −60% | brak | 1–2× |
| AV1 (MP4) | ok. −98% | mała | 6–9× |

Dlaczego nie ma bezstratnego AVIF i AV1? W pomiarach wyszły większe niż WebP i H.264.

## Dobrze wiedzieć

- Pliki trafiają do `Pictures/Dumpy`. Folder zmienisz w ustawieniach.
- Przy plikach upuszczonych w róg **oryginał zawsze zostaje**. Jeśli wynik byłby większy, Dumpy go nie zapisuje
  (wyjątek: HEIC, bo tam często chodzi o samą zmianę formatu).
- Zwykłe JPG i MP4 są już skompresowane stratnie. Żeby je zmniejszyć, wybierz AVIF lub AV1.
- Bezstratne MKV otwórz w VLC lub mpv. QuickTime raczej go nie odtworzy.
- Surowe nagranie leży na dysku do końca konwersji. Pełnoekranowa animacja w 4K to nawet 5–6 GB na minutę.
- Metadane zdjęć (także lokalizacja) przechodzą do nowego pliku.

**Ograniczenia:** nagrania są bez dźwięku. Na macOS nagrywany jest tylko główny ekran, na Windowsie wszystkie naraz.
Obrazy 16-bitowe i CMYK są pomijane, żeby nie stracić danych.

## Dla programistów

Python 3.10+ z Tk.

    python -m venv .venv
    .venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip
    .venv/bin/python app.py                       # Windows: .venv\Scripts\python
    .venv/bin/python test_app.py

Budowanie (osobno na każdym systemie, wymaga `pip install pyinstaller`):

    ./build_mac.sh             # na własny użytek, kolejne wersje zachowują zgodę na nagrywanie ekranu
    ./build_mac.sh release     # do udostępniania
    pyinstaller --windowed --name Dumpy --icon logo/dumpy.png --collect-all imageio_ffmpeg --collect-all pillow_heif --collect-all tkinterdnd2 app.py     # Windows

## Licencja

[GPL-3.0](LICENSE). Gotowe paczki zawierają też FFmpeg i inne biblioteki, lista jest w [THIRD_PARTY.md](THIRD_PARTY.md).
