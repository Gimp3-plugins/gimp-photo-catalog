# Katalog zdjęć dla GIMP 3 — 1.3.0

Gotowa wtyczka dla Windows: pełny katalog zdjęć uruchamiany przez **Plik → Katalog zdjęć…**, z otwieraniem wybranego zdjęcia w GIMP.

## Pobieranie i instalacja

1. Pobierz **Katalog-zdjec-GIMP3-Windows-1.3.zip** z sekcji Assets i rozpakuj cały plik ZIP.
2. Zamknij GIMP oraz katalog zdjęć.
3. Uruchom `install.ps1` z rozpakowanego folderu.
4. Uruchom GIMP i wybierz **Plik → Katalog zdjęć…**.

Pakiet zawiera aplikację oraz potrzebne biblioteki — nie wymaga osobnego instalowania Pythona, Qt, darktable ani RawTherapee. Plik **SHA256-1.3.txt** pozwala sprawdzić integralność pobranego ZIP.

**Nie kopiuj folderu KatalogZdjec bezpośrednio do plug-ins.** Użyj instalatora. Archiwa GitHub **Source code** zawierają źródła bez gotowego programu.

## Funkcje

- Import plików, folderów i urządzeń, skanowanie katalogu SQLite oraz EXIF.
- Galeria, duży podgląd, filtry, tagi, oceny, ulubione, duplikaty i GPS.
- Porządkowanie według dat, kosz z cofaniem i weryfikowane kopie zapasowe.
- „Otwórz w GIMP” w galerii, podglądzie i menu miniatury.
- Wywoływanie RAW do pełnowymiarowego TIFF RGB 16-bit; oryginał pozostaje bez zmian.
- Minimalizowanie katalogu przy otwieraniu zdjęcia; widoczne okno konwersji.
- Automatyczne zamykanie katalogu po zamknięciu GIMP, z bezpiecznym zatrzymaniem zadań.
- Języki polski/angielski i motywy jasny/ciemny/systemowy.

Zweryfikowano na Windows i GIMP **3.2.8**: 95 testów zaliczonych, 1 pominięty, Ruff oraz integracyjne sprawdzenie uruchamiania i zamykania GIMP. GIMP 3.0, wszystkie odmiany RAW oraz fizyczne urządzenia wymagają osobnych prób. TIFF-y powstałe z RAW są przechowywane w lokalnym cache; jego lokalizację i ograniczenia opisuje README.

---

Windows photo catalog plug-in for GIMP 3. Download the ready-to-use ZIP from **Assets**, extract it and run `install.ps1` with GIMP closed. Includes RAW development to 16-bit TIFF, photo organization, tagging, backups, automatic minimization and shutdown together with GIMP. Tested with GIMP 3.2.8. The GitHub Source code archives do not include the compiled application.
