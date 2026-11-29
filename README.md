# Katalog zdjęć — wtyczka GIMP 3

**[Pobierz gotową wtyczkę dla Windows — najnowsze wydanie](https://github.com/Gimp3-plugins/gimp-photo-catalog/releases/latest)**

W sekcji **Assets** wybierz `Katalog-zdjec-GIMP3-Windows-1.3.zip`, rozpakuj cały pakiet i uruchom `install.ps1`. Archiwa **Source code** zawierają kod źródłowy, bez gotowej aplikacji.

Wtyczka dodaje **Plik → Katalog zdjęć…**. Uruchamia pełny katalog w osobnym oknie Qt. Przycisk **Otwórz w GIMP** znajduje się w galerii, podglądzie i menu prawego przycisku miniatury. Dla zwykłych formatów otwiera oryginalny plik; RAW wywołuje do TIFF 16-bit. Katalog pozostaje otwarty.

Po kliknięciu **Otwórz w GIMP** katalog minimalizuje się na pasek zadań, również przy otwieraniu z podglądu. Okno postępu konwersji RAW pozostaje widoczne. Po udanym otwarciu katalog pozostaje zminimalizowany; przy błędzie wraca na ekran z komunikatem.

Katalog uruchomiony z menu GIMP zamyka się automatycznie po zakończeniu tej instancji edytora, również gdy jest zminimalizowany lub ma otwarty podgląd. Aktywne zadania katalogu otrzymują żądanie bezpiecznego anulowania; rozpoczęte wywoływanie RAW kończy obliczenia bez ponownego uruchamiania zamkniętego GIMP. Katalog uruchomiony samodzielnie działa niezależnie.

## Instalacja Windows

Zamknij GIMP. W PowerShell, w katalogu tego pakietu:

```powershell
.\install.ps1
```

Instalator wybiera istniejący profil GIMP 3.2 lub 3.0. Można wskazać inny: `./install.ps1 -GimpProfile 'D:\profil-GIMP'`. Poprzednia wersja wtyczki otrzymuje kopię. Po uruchomieniu GIMP wybierz **Plik → Katalog zdjęć…**. Gotowa aplikacja jest w `dist/KatalogZdjec`; nie wymaga Pythona ani Qt na komputerze odbiorcy. Nie przenoś samego EXE bez folderu `_internal`.

**Nie kopiuj folderu `dist/KatalogZdjec` bezpośrednio do `plug-ins`.** GIMP potraktuje EXE jak wtyczkę, uruchomi katalog podczas startu i będzie czekać. Użyj instalatora: umieszcza aplikację w podfolderze właściwej wtyczki. Wersja 1.1 przenosi błędny folder `plug-ins/KatalogZdjec` do `plugin-backups` poza obszarem skanowania. Kopie wcześniejszych instalacji również trafiają do `plugin-backups`.

Odinstalowanie: usuń wyłącznie folder `photo-catalog` z katalogu `plug-ins` swojego profilu GIMP. Zdjęcia i bazy pozostają w wybranych bibliotekach.

## Zachowane funkcje

Wykorzystano moduły `core` i `gui` programu źródłowego, zamiast zastępować je uproszczoną galerią. Dostępne są:

- katalog SQLite, skanowanie przyrostowe, miniatury i sumy SHA-256;
- import plików, folderów, USB, kart oraz urządzeń MTP/PTP, wznawianie transferów i kontrola kopii;
- kopiowanie i przenoszenie według dat EXIF, układy rok/tydzień, miesiąc, dzień i własny schemat z podglądem planu;
- wyszukiwanie, daty, format, aparat, GPS, ulubione, oceny i tagi, sortowanie i wykrywanie duplikatów;
- duży podgląd, EXIF, mapa GPS, powiększanie, nawigacja i niedestrukcyjny obrót;
- kosz, cofanie, usuwanie grup, weryfikowane kopie ZIP, anulowanie zadań;
- polski i angielski, motywy i zapamiętywanie ustawień.

Szczegóły i dotychczasowe ograniczenia opisuje [README-original.md](README-original.md). RAW w galerii korzysta z podglądu osadzonego. Od wersji 1.1 przycisk GIMP wywołuje RAW przez dołączony LibRaw/rawpy do pełnowymiarowego TIFF RGB 16-bit z profilem sRGB i balansem bieli aparatu. Nie wymaga darktable ani RawTherapee. Wywoływanie odbywa się w tle z oknem postępu; błąd pliku jest pokazywany w katalogu. To automatyczne wywołanie, bez panelu regulacji RAW.

Plik źródłowy pozostaje bez zmian. Kopie TIFF są przechowywane w `%LOCALAPPDATA%/PhotoCatalog/gimp-raw`, ponownie używane dla niezmienionego źródła i mogą zajmować około 140 MB dla 24 MP. Można je usunąć ręcznie po zakończeniu pracy i zapisaniu edycji w innym miejscu. Katalogowy obrót podglądu nie jest nakładany na obraz otwierany w GIMP. Katalog używa dotychczasowego formatu bazy i ustawień PhotoCatalog; otwarcie starszej bazy może uruchomić odziedziczoną migrację z kopią `.before-v2.bak`.

## Uruchomienie i budowanie ze źródeł

Pakiet Windows zbudowano na Pythonie 3.12. Potrzebne są Pillow, PyQt5 lub PySide6, numpy, rawpy, tifffile i pywin32 na Windows. ExifRead 3.5.1, rawpy 0.28.0 i tifffile dołączono w `vendor` wraz z licencjami. Dołączone rozszerzenie rawpy jest przeznaczone dla Windows/Python 3.12; dla innego systemu lub Pythona zainstaluj odpowiednią wersję z requirements.txt.

```powershell
python main.py
python main.py --smoke-test
$env:PYTHONPATH = "$PWD\vendor"
python -m pytest -q
python -m ruff check core gui main.py tests plug-ins
.\build.ps1
```

Budowanie wymaga PyInstaller. Nie instaluje zależności automatycznie. `PHOTO_CATALOG_GIMP` pozwala wskazać konkretny plik GIMP 3. `PHOTO_CATALOG_SETTINGS` izoluje ustawienia.

Architektura: natywna rejestracja Python/GObject w GIMP 3 → osobny proces katalogu Qt → przekazanie ścieżki do GIMP przez CLI bez powłoki. Dzięki temu GIMP z Pythonem 3.14 i katalog z Pythonem 3.12 nie mieszają bibliotek. Nie jest to panel dokowalny GTK.

Podstawa API: https://developer.gimp.org/resource/writing-a-plug-in/tutorial-python/

## Wyniki sprawdzenia

Lokalnie: **95 testów zaliczonych, 1 pominięty** (dowiązania Windows), Ruff bez błędów. Testy obejmują TIFF 16-bit, cache, błędny RAW i działającą pętlę zdarzeń podczas wywoływania. Test `tools/verify_gimp.py` na GIMP **3.2.8** potwierdza rejestrację wtyczki i uruchomienie gotowego EXE. Zmienna `PHOTO_CATALOG_SMOKE_RAW` pozwala dodatkowo zweryfikować rzeczywisty RAW i import TIFF 16-bit do GIMP.

Test zamykania (`tools/verify_gimp_shutdown.py`) potwierdził, że rzeczywisty GIMP 3 uruchamia katalog, a po zakończeniu edytora katalog również kończy pracę. Sprawdzono anulowanie zadania w tle, zminimalizowane okno i otwarty podgląd.

Nie wykonano prób z fizycznymi telefonami/aparatami, wszystkimi formatami RAW ani GIMP 3.0.

## Licencje

Kod katalogu i wtyczki jest udostępniony na warunkach [MIT](LICENSE), z zachowaniem informacji o autorze programu źródłowego. Zależności zachowują własne licencje; informacje i teksty licencji dołączono w `THIRD_PARTY_NOTICES.md` oraz folderze `_internal/licenses` gotowego pakietu Windows.

