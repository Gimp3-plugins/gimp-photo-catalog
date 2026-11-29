# Historia zmian

## 1.3.0 — 2026-11-29

- Pełny katalog zdjęć dostępny przez **Plik → Katalog zdjęć…** w GIMP 3.
- Import, EXIF, katalog SQLite, filtry, tagi, oceny, ulubione, porządkowanie, kosz, cofanie i kopie zapasowe.
- Otwieranie zdjęć w GIMP z galerii, podglądu i menu miniatury.
- Wywoływanie RAW przez LibRaw do TIFF RGB 16-bit z profilem sRGB, bez modyfikowania oryginału.
- Minimalizowanie katalogu po kliknięciu „Otwórz w GIMP”; okno konwersji pozostaje widoczne.
- Automatyczne zamykanie katalogu po zakończeniu instancji GIMP, z bezpiecznym zatrzymaniem operacji w tle.
- Instalator Windows z kopią poprzedniej instalacji i naprawą błędnie umieszczonego programu w `plug-ins`.

Sprawdzone na Windows i GIMP 3.2.8: 95 testów zaliczonych, 1 pominięty, Ruff oraz testy uruchomienia i zamykania rzeczywistego GIMP. Gotowy ZIP zawiera Python, Qt i dekodery; ich osobna instalacja nie jest wymagana.
