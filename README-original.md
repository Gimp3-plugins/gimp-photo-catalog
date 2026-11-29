# Katalog zdjęć

Aplikacja Windows / Linux do katalogowania zdjęć, importu i porządkowania według EXIF.
Interfejs: polski i angielski. Motywy: jasny, ciemny i systemowy.

## Uruchomienie ze źródeł

Wymagany Python 3.10 lub nowszy.

```console
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux:
# source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Domyślnie instalowany jest PyQt5. Jeśli jest niedostępny, aplikacja może korzystać z istniejącej instalacji PySide6. W kompilacji używana jest jedna z tych bibliotek.

## Katalog i skanowanie

Wybierz folder, którym aplikacja ma zarządzać. Baza SQLite jest przechowywana w jego głównym katalogu. Pierwszy skan odczytuje EXIF, tworzy miniatury i oblicza SHA-256; duże kolekcje mogą wymagać czasu. Kolejne skany pomijają niezmienione pliki według rozmiaru i czasu modyfikacji.

Po kompletnym, udanym skanie usuwane są nieaktualne wpisy bazy. Anulowanie, błąd odczytu lub brak dostępu nie powodują usunięcia wpisów. Skanowanie, import, porządkowanie, usuwanie grup i tworzenie kopii działają w tle. Przycisk „Anuluj operację” żąda bezpiecznego zatrzymania. Zamknięcie programu podczas zadania czeka na jego zakończenie.

Starsza baza jest aktualizowana automatycznie przy otwarciu. Przed rozszerzeniem istniejącej, niepustej bazy powstaje plik `.before-v2.bak`. Aktualizacja zachowuje zapisane obroty.

## Import

- Ctrl+I: folder, USB, karta SD lub wykryte urządzenie.
- Ctrl+Shift+I: wybrane pliki.
- Identyczne pliki są pomijane według zawartości, również gdy mają różne nazwy.
- Różne zdjęcia o takiej samej nazwie otrzymują bezpieczne dopiski.
- Źródło i katalog docelowy nie mogą zawierać się wzajemnie.
- Plik jest publikowany dopiero po skopiowaniu i sprawdzeniu sum kontrolnych.
- Przerwane kopie pozostają jako pliki częściowe; ponowienie importu wznawia transfer po porównaniu zapisanego fragmentu ze źródłem.
- Po imporcie nowe zdjęcia z folderu Import są przenoszone do wybranego układu folderów. Pozostała biblioteka nie jest automatycznie przenoszona.

Windows: dyski wymienne oraz wirtualne foldery MTP/PTP dostępne przez Windows Shell. Telefon musi być odblokowany i mieć włączony transfer plików lub zdjęć. Do obsługi MTP/PTP wymagany jest pywin32, instalowany warunkowo na Windows. Zgodność zależy od sterownika urządzenia i udostępnienia strumienia pliku przez Windows.

Linux: zamontowane dyski w /media i /run/media, urządzenia MTP/PTP udostępnione przez GVFS.

## Porządkowanie

Przycisk „Porządkuj zdjęcia” pozwala wybrać kopiowanie lub przenoszenie oraz układ:

| Układ | Przykład |
|---|---|
| Rok ISO / tydzień ISO | 2024/W18 |
| Rok / miesiąc | 2024/05 |
| Rok / miesiąc / dzień | 2024/05/01 |
| Własny schemat | `{year}/{month:02d}/Sesja` |

Pola własnego schematu: `{year}`, `{month}`, `{day}`, `{week}`, `{iso_year}`. Ścieżka musi pozostać wewnątrz katalogu. Rok ISO na przełomie grudnia i stycznia może różnić się od roku kalendarzowego.

Przed zatwierdzeniem można rozwinąć szczegóły i sprawdzić wszystkie ścieżki źródłowe i docelowe. Powtórne porządkowanie pomija identyczne kopie. Przy przenoszeniu baza jest aktualizowana po każdym pliku, aby błąd kolejnego pliku nie pozostawił wszystkich wcześniejszych ścieżek nieaktualnych.

## Kosz i cofanie

Usuwanie wymaga potwierdzenia i przenosi pliki do kosza katalogu. Zdjęcia nie są trwale kasowane. Ctrl+Z przywraca ostatnie zdjęcie wraz z obrotem, oceną, ulubionymi i tagami. Operację można powtarzać. Przywracanie nie nadpisuje istniejących plików. Kosz działa również po ponownym uruchomieniu.

Usuwanie tygodnia lub roku dotyczy wyłącznie wskazanych rekordów zdjęć. Inne pliki i foldery pozostają. Pliki spoza zarządzanego katalogu i dowiązania nie są usuwane.

## Wyszukiwanie i oznaczanie

Wyszukuj w całym katalogu po nazwie lub tagu. Filtry obejmują daty od/do (RRRR-MM-DD), format, model aparatu, GPS, ulubione oraz minimalną ocenę 0–5. „Wyczyść filtry” pokazuje cały katalog. Kliknięcie tygodnia pokazuje jego zdjęcia.

Menu pod prawym przyciskiem miniatury pozwala nadać ocenę, oznaczyć ulubione i zapisać tagi oddzielone przecinkami. Dostępne jest sortowanie według daty, nazwy i oceny.

Plik → Wykryj duplikaty pokazuje grupy zdjęć o identycznym SHA-256. Nie usuwa ich automatycznie.

## Podgląd

Pojedyncze kliknięcie otwiera duży podgląd dopasowany do okna aplikacji. Panel EXIF jest dostępny pod przyciskiem „Informacje”. Strzałki lewo/prawo zmieniają zdjęcia, kółko myszy zmienia powiększenie, klawisz 0 przywraca dopasowanie. Obrót jest niedestrukcyjny: zapisywany w bazie, bez modyfikacji oryginału.

Obsługiwane formaty standardowe: JPEG, PNG, TIFF/TIF, WebP. RAW: m.in. CR2, CR3, NEF, ARW, DNG, ORF, RW2 i RAF. Podgląd RAW korzysta z osadzonego JPEG do 2560 × 2560; jeśli plik nie zawiera rozpoznawalnego podglądu w pierwszych 20 MB i nie jest czytelny dla Pillow, obraz może być niedostępny. To nie jest pełny silnik wywoływania RAW. HEIC wymaga dodatkowego dekodera i obecnie nie jest oferowany jako obsługiwany format.

## Kopia zapasowa

Plik → Utwórz kopię zapasową zapisuje ZIP poza katalogiem zdjęć. Można dołączyć oryginały albo zapisać tylko bazę i ustawienia. Kopia bazy powstaje przez SQLite Backup API. Program sprawdza archiwum oraz sumy SHA-256 plików. Istniejąca kopia nie zostaje nadpisana. Kosz i częściowe transfery nie są dołączane.

Kopia bez zdjęć nie zabezpiecza oryginałów. Przechowuj pełną kopię na innym nośniku. Archiwum zawiera `catalog.db`, `settings.json`, `manifest.json` i opcjonalnie folder `photos/`.

## Ustawienia

Język, motyw, ostatni katalog i układ folderów są zapamiętywane. Windows: `%APPDATA%/PhotoCatalog/settings.ini`; Linux: `~/.config/PhotoCatalog/settings.ini`. Starsze ustawienia Qt są odczytywane przy pierwszym uruchomieniu nowej wersji. Do izolowanych uruchomień i testów można ustawić `PHOTO_CATALOG_SETTINGS` na własny plik INI.

## Testy i budowanie

```console
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check core gui main.py tests
python -m compileall -q core gui main.py
```

Testy GUI uruchamiają się z platformą Qt offscreen. Test rzeczywistych dowiązań może być pominięty na Windows bez odpowiednich uprawnień. Testy nie potwierdzają zgodności ze wszystkimi aparatami, telefonami ani formatami RAW.

Windows: `build_windows.bat` tworzy `dist/KatalogZdjec/KatalogZdjec.exe`; opcjonalny instalator wymaga Inno Setup. Linux: `bash build_appimage.sh`. Pobierane narzędzie AppImage ma przypiętą wersję i sprawdzaną sumę kontrolną. Instalatory i skrypty budowania nie uruchamiają się podczas startu aplikacji.

## Autor

Marek Zettel — https://zetmar.net.pl

### Kontrola zależności i stanu paczki

Budowanie przerywa się, jeśli brakuje wymaganych modułów, zamiast tworzyć paczkę pozbawioną obsługi RAW lub urządzeń Windows. Odczyt RAW bez exifread zwraca jawny błąd; aplikacja nie zastępuje wtedy po cichu daty wykonania datą pliku.

`python main.py --smoke-test` uruchamia kontrolę startu na tymczasowym katalogu z jednym zdjęciem. Wersja skompilowana przyjmuje ten sam parametr. Test nie korzysta ze zdjęć ani ustawień użytkownika.

Pakiet Windows 1.1 zawiera PySide6, Pillow, ExifRead i obsługę urządzeń Windows. Nie wymaga instalowania Pythona. Konfiguracja kompilacji zapobiega dołączaniu niezgodnej biblioteki ICU z innych narzędzi na PATH. Test `--smoke-test` obejmuje również odczyt daty EXIF z pliku DNG.

Testy fizycznych aparatów i telefonów oraz uruchomienie Linux pozostają do wykonania. Starszy folder dist zawiera poprzednie pliki robocze; korzystaj z instalatora 1.1 lub nowego pakietu przenośnego wskazanego przy wydaniu.

## Interfejs 1.2

Nowy układ wyróżnia otwieranie katalogu i import. Panel boczny zawiera wszystkie zdjęcia, ulubione oraz tygodnie. Dodatkowe filtry są zwijane; pola mają widoczne podpisy, a błędne daty są wyjaśniane przy formularzu. W mniejszym oknie po zastosowaniu filtrów panel zamyka się, aby oddać miejsce zdjęciom.

Karty miniatur pokazują nazwę, datę, ocenę i oznaczenie ulubionych. Suwak zmienia rozmiar miniatur i zapamiętuje wybór. Enter otwiera zaznaczone zdjęcie, Ctrl+F przenosi fokus do wyszukiwania. Puste widoki wyjaśniają kolejny krok. Zmiana języka zachowuje wyszukiwanie, sortowanie i wybrany tydzień.

Motywy mają wspólną skalę odstępów i kontrastowe kolory. Import oraz podgląd zdjęcia korzystają z tego samego stylu. Podgląd ma widoczne sterowanie powiększeniem; niedostępna mapa GPS ma wyjaśnienie. Pliki zdjęć i struktura bazy nie są zmieniane przez modernizację wyglądu.

## Podgląd 1.3

Pojedyncze kliknięcie zdjęcia otwiera podgląd wielkości okna aplikacji. Cały obraz jest dopasowany z zachowaniem proporcji, również po zmianie rozmiaru okna. Panel metadanych jest domyślnie ukryty i można go włączyć przyciskiem „Informacje”. Przycisk „Wróć do galerii” lub Esc zamyka podgląd. Powiększanie, obrót oraz przechodzenie między zdjęciami pozostają dostępne.
