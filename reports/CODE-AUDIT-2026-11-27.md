# Audyt Music Catalog Manager 0.6.0

Data: 27 listopada 2026. Commit: `ae0a41b` (drzewo robocze czyste). Audyt według skilla `code-audit`; kodu aplikacji nie zmieniano.

## 1. Podsumowanie

Music Catalog Manager to desktopowy katalog i odtwarzacz lokalnej muzyki dla Windows (Python 3.12, PySide6/Qt, Mutagen, SQLite, HTTPX, Pillow). Punkt startowy: `src/music_catalog_manager/main.py`; dane: `database/store.py`; usługi w `services/`, interfejs w `ui/` (mixiny wokół `MainWindow`).

**Ogólny stan: dobry.** Wszystkie błędy z audytu 13.11.2026 (B1–B6, S1, P1) zostały naprawione i mają testy regresyjne. Kod ma solidne zabezpieczenia: atomowe zapisy, walidację ZIP/SQLite, parametryzowane zapytania, blokadę profilu. Nie znaleziono błędów klasy Krytyczny ani podatności bezpieczeństwa.

**Największe ryzyka:** (1) utrata sesji odtwarzania przy starcie dla dużych bibliotek, (2) jeden brakujący plik w cache okładek blokuje kopie zapasowe oraz usuwanie folderów i czyszczenie biblioteki, (3) zapis komentarza do MP3 kasuje wszystkie ramki COMM, w tym dane gapless iTunes.

Weryfikacja:

| Sprawdzenie | Wynik |
|---|---|
| `pytest` (offscreen) | **113 passed**, 39 s |
| `ruff check src tests scripts` | brak uwag (konfiguracja obejmuje tylko reguły E9/F63/F7/F82) |
| `mypy` | brak uwag (konfiguracja obejmuje tylko 4 pliki) |
| Reprodukcje na tymczasowych profilach | 4 błędy potwierdzone uruchomieniem (oznaczone **Potwierdzony**) |

## 2. Błędy

### H1. Sesja odtwarzania ginie przy starcie dużej biblioteki

- **Ważność: Wysoki. Potwierdzony** (30 000 utworów: sesja utracona w 4 z 5 prób; 2 000 utworów: przywrócona).
- Lokalizacja: [window.py:309](../src/music_catalog_manager/ui/window.py:309), [library_views.py:147](../src/music_catalog_manager/ui/library_views.py:147), [session.py:21](../src/music_catalog_manager/services/session.py:21), [playback.py:170](../src/music_catalog_manager/ui/playback.py:170).
- Problem: wątek wczytujący sesję trafia do `query_workers`. Pierwszy wynik strony biblioteki przy zapisanym widoku (`pending_view`) wywołuje ponownie `load_library()`, która anuluje **wszystkie** `query_workers`, także wątek sesji. `session.load()` po anulowaniu zwraca pustą kolejkę zamiast zgłosić `Cancelled`, więc `restore_session()` ustawia pustą kolejkę.
- Wpływ: funkcja „przywracanie sesji” losowo nie działa. Przy zamknięciu `save_session()` zapisuje pustą kolejkę, więc sesja przepada trwale.
- Poprawka: trzymać wątek sesji poza `query_workers` (osobny atrybut) albo anulować tylko wątki stron; w `session.load()` zgłaszać `Cancelled`; nie nadpisywać zapisanej sesji, dopóki przywracanie nie zakończy się sukcesem.

```python
# window.py — restore_playback_session
self.session_worker = Worker(lambda cancel, progress: session.load(self.store, cancel), self)
# zamiast self.query_workers.add(worker); shutdown/closeEvent czekają osobno na session_worker
```

### H2. Brak jednego pliku w cache okładek blokuje kopie, usuwanie folderu i czyszczenie biblioteki

- **Ważność: Wysoki. Potwierdzony** (usunięto plik `artwork/*.jpg` → `library_cleanup.remove` kończy się `FileNotFoundError`, utwory zostają).
- Lokalizacja: [backup.py:149](../src/music_catalog_manager/services/backup.py:149)–[154](../src/music_catalog_manager/services/backup.py:154), [library_cleanup.py:39](../src/music_catalog_manager/services/library_cleanup.py:39); analogicznie [portable_backup.py:49](../src/music_catalog_manager/services/portable_backup.py:49).
- Problem: `backup.create()` dodaje do archiwum każdy plik wskazany w tabeli `artwork` bez sprawdzenia, czy istnieje. Usuwanie folderu i czyszczenie biblioteki wymagają udanej kopii.
- Wpływ: po ręcznym sprzątaniu profilu, przerwanym zapisie lub synchronizacji chmurowej użytkownik nie może utworzyć kopii ani usunąć niczego z katalogu, a interfejs nie podpowiada przyczyny ani naprawy.
- Poprawka: w migawce SQLite (nie w żywej bazie) usuwać wiersze `artwork` wskazujące na brakujące pliki, zanim powstanie manifest; liczbę pominiętych okładek zwracać w wyniku. Walidacja przy przywracaniu pozostaje bez zmian, bo migawka będzie spójna.

```python
with closing(sqlite3.connect(snapshot)) as db:
    names = [r[0] for r in db.execute('SELECT DISTINCT path FROM artwork')]
    missing = [n for n in names if not (store.cache / n).is_file()]
    db.executemany('DELETE FROM artwork WHERE path=?', ((n,) for n in missing))
    db.commit()
```

### M1. Zapis komentarza w MP3 kasuje wszystkie ramki COMM; odczyt pokazuje dane techniczne iTunes

- **Ważność: Średni. Potwierdzony.**
- Lokalizacja: zapis [metadata.py:130](../src/music_catalog_manager/services/metadata.py:130)–[133](../src/music_catalog_manager/services/metadata.py:133) (`tags.delall('COMM')`), odczyt [metadata.py:44](../src/music_catalog_manager/services/metadata.py:44)–[45](../src/music_catalog_manager/services/metadata.py:45) (pierwsza ramka, dowolny `desc`).
- Dowód: plik z ramkami `iTunNORM`, `iTunSMPB` i zwykłym komentarzem po zapisie pola Komentarz ma tylko jedną ramkę COMM. Plik z samą ramką `iTunNORM` pokazuje w polu Komentarz `" 0000044E 00000000"`.
- Wpływ: **Zapisz tagi z bazy do plików** zapisuje pełny zestaw pól, więc dotyczy każdego takiego MP3. Utrata `iTunSMPB` psuje odtwarzanie bez przerw w innych programach; komentarze w innych językach znikają. Techniczny ciąg iTunNORM może trafić do pola komentarza i zostać utrwalony. Kopia oryginału pozwala odzyskać plik, jeśli była włączona.
- Poprawka: czytać i zapisywać wyłącznie `COMM` z pustym `desc` (np. klucz `COMM::eng` / filtr `frame.desc == ''`); usuwać tylko tę ramkę. Ten sam wzorzec dla WAV/AIFF (ID3).

### M2. Operacje na plikach czyszczą kolejkę odtwarzania bez zapisu sesji

- **Ważność: Średni (UX). Potwierdzony analizą kodu.**
- Lokalizacja: [playback.py:355](../src/music_catalog_manager/ui/playback.py:355) (`set_busy(True)` → `release()` → `queue = []`), wywołanie w [window.py:439](../src/music_catalog_manager/ui/window.py:439).
- Problem: zwolnienie pliku jest potrzebne, ale wraz z nim przepada cała kolejka. Edycja tagów z zapisem do pliku, zmiana nazwy, przywrócenie audio lub kopii w trakcie słuchania kończy odsłuch bez możliwości kontynuacji.
- Poprawka: w `set_busy(True)` zapamiętać kolejkę, indeks i pozycję, zwolnić tylko `QMediaPlayer`; po zakończeniu operacji przywrócić kolejkę (bez autoodtwarzania) i odświeżyć rekordy przez `store.track(id)`.

### M3. Monitor folderów skanuje całą bibliotekę co 30 s i przy każdym starcie

- **Ważność: Średni (wydajność). Potwierdzony analizą kodu; nie mierzono.**
- Lokalizacja: [folder_monitor.py:43](../src/music_catalog_manager/ui/folder_monitor.py:43)–[50](../src/music_catalog_manager/ui/folder_monitor.py:50), [folder_watch.py:10](../src/music_catalog_manager/services/folder_watch.py:10).
- Problem: każde odpytanie wykonuje `os.walk` i `stat` dla wszystkich plików wszystkich folderów; pierwsze odpytanie po starcie uruchamia pełny `scan()` każdego folderu. `QFileSystemWatcher` obserwuje tylko katalogi główne, więc zmiany w podfolderach i tak wykrywa dopiero odpytanie.
- Wpływ: stałe obciążenie dysku/NAS przy dużych kolekcjach, wybudzanie dysków sieciowych, opóźnione operacje użytkownika (`start()` czeka na anulowanie monitora).
- Poprawka: przy starcie porównywać z zapisaną migawką lub skanem tylko `mtime` katalogów; obserwować podkatalogi (z limitem) albo użyć `ReadDirectoryChangesW`; wydłużyć interwał dla udziałów sieciowych i dodać ustawienie interwału.

### L1. Zmiana nazwy różniąca się tylko wielkością liter jest cicho pomijana

- **Ważność: Niski. Potwierdzony** (`song.mp3` → szablon `{title}` = `Song`: podgląd pokazuje `Song.mp3`, plik pozostaje `song.mp3`, brak komunikatu).
- Lokalizacja: [rename.py:68](../src/music_catalog_manager/services/rename.py:68) — `source == target` porównuje ścieżki Windows bez rozróżniania wielkości liter.
- Poprawka: porównywać `str(source) == str(target)`; dla zmiany samej wielkości liter wykonać rename przez nazwę tymczasową.

### L2. Domyślny język w Ustawieniach różni się od języka startowego

- **Ważność: Niski. Potwierdzony analizą kodu.**
- Lokalizacja: [window.py:59](../src/music_catalog_manager/ui/window.py:59) (domyślnie z ustawień regionalnych) vs [window.py:745](../src/music_catalog_manager/ui/window.py:745) (domyślnie `'pl'`).
- Wpływ: użytkownik z angielskim Windows, który nigdy nie zapisał języka, otwiera Ustawienia, wpisuje np. kontakt i klika Zapisz — aplikacja przełącza się na polski.
- Poprawka: jedna funkcja `default_language()` używana w obu miejscach.

### L3. Uszkodzony identyfikator MusicBrainz w tagach blokuje wyszukiwanie metadanych

- **Ważność: Niski. Potwierdzony analizą kodu.**
- Lokalizacja: [musicbrainz.py:82](../src/music_catalog_manager/services/musicbrainz.py:82), [musicbrainz.py:86](../src/music_catalog_manager/services/musicbrainz.py:86).
- Problem: `uuid.UUID()` dla błędnego MBID z pliku zgłasza `ValueError`; nie ma przejścia do wyszukiwania po tytule/wykonawcy.
- Poprawka: przy błędnym UUID pominąć tę gałąź i użyć wyszukiwania tekstowego; w podglądzie zaznaczyć, że MBID był nieprawidłowy.

### L4. „Odtwórz folder” odtwarza cały zarejestrowany folder główny

- **Ważność: Niski (UX). Potwierdzony analizą kodu.**
- Lokalizacja: [library_views.py:111](../src/music_catalog_manager/ui/library_views.py:111) — filtr `root_id`.
- Wpływ: przy jednym folderze głównym `D:\Muzyka` polecenie z menu kontekstowego utworu odtwarza całą bibliotekę, a nie katalog, w którym leży utwór.
- Poprawka: dodać filtr prefiksu ścieżki (katalog nadrzędny utworu) albo przemianować polecenie na „Odtwórz folder biblioteki”.

### L5. Drobne

- [store.py:134](../src/music_catalog_manager/database/store.py:134): `edit()` dla nieistniejącego `id` kończy się `TypeError` (`None[0]`) zamiast czytelnego błędu; możliwe, gdy utwór usunięto w tle przez monitor folderów.
- [musicbrainz.py:39](../src/music_catalog_manager/services/musicbrainz.py:39): `http-cache` w profilu nigdy nie jest czyszczony (pliki starsze niż 7 dni są tylko ignorowane).
- [playback.py:290](../src/music_catalog_manager/ui/playback.py:290): po zmianie filtra przycisk Odtwórz/Pauza i spacja nie pauzują bieżącego utworu, tylko uruchamiają nową kolejkę. To udokumentowane zachowanie 0.5.1, ale łatwo zaskakuje; pauzowanie bez zmiany kolejki powinno być zawsze dostępne (np. osobny skrót lub przycisk w pasku).

## 3. Bezpieczeństwo

Nie potwierdzono nowych podatności. Stan elementów wrażliwych:

- **Naprawione od poprzedniego audytu:** neutralizacja formuł w CSV ([export.py:12](../src/music_catalog_manager/services/export.py:12)); pełna walidacja schematu przywracanej bazy wraz z migracją w katalogu tymczasowym ([backup.py:41](../src/music_catalog_manager/services/backup.py:41)); import playlist dopasowuje ścieżki leksykalnie, bez rozwiązywania obcych udziałów UNC ([playlists.py:141](../src/music_catalog_manager/services/playlists.py:141)) — hipoteza z poprzedniego audytu jest zamknięta.
- **Poprawne:** parametryzowane zapytania i zamknięte listy pól (biblioteka, inteligentne playlisty); XML bez DTD/ENTITY; limity rozmiaru ZIP, obrazów i odpowiedzi HTTP; bezpieczne nazwy w archiwach przenośnych (zarezerwowane nazwy Windows, `..`, znaki sterujące); usuwanie kopii tylko w katalogu profilu z potwierdzeniem; blokada pojedynczej instancji profilu.
- **Do rozważenia:** `restore_portable_collection` uruchamia nowy proces z `sys.executable`; przy uruchomieniu ze źródeł zależy to od aktywnego interpretera — to akceptowalne, ale warto logować użytą komendę.
- Aplikacja nie ma serwera, logowania ani sesji sieciowych; CORS/CSRF nie mają zastosowania. Przegląd nie obejmował magazynów poświadczeń.

## 4. Wydajność i jakość

- **Monitor folderów** — patrz M3; największe stałe obciążenie aplikacji.
- **`session.load()`** wczytuje wszystkie utwory do słownika, by odtworzyć kilka pozycji ([session.py:17](../src/music_catalog_manager/services/session.py:17)). Wystarczy `WHERE id IN (...)` dla identyfikatorów z kolejki; skróci to też okno wyścigu z H1.
- **`library_cleanup.summary()`** liczy właściciela każdego utworu w Pythonie i buduje `IN (...)` z identyfikatorów ([library_cleanup.py:16](../src/music_catalog_manager/services/library_cleanup.py:16)); wywoływane w wątku UI. Po `reconcile_roots` wystarczy `WHERE root_id=?`.
- **Martwy kod i importy:** klasa `Filter` w [models.py:67](../src/music_catalog_manager/ui/models.py:67) nie jest używana; w `window.py` nieużywane importy (`csv`, `QAbstractTableModel`, `QSortFilterProxyModel` i inne). Ruff z obecnym zestawem reguł tego nie wykrywa.
- **Importy wewnątrz pętli:** `import stat` w pętli [store.py:175](../src/music_catalog_manager/database/store.py:175), `import re` i definicja funkcji w pętli [backup.py:60](../src/music_catalog_manager/services/backup.py:60).
- **Duplikacja:** budowanie nazwy wykonawcy z `artist-credit` i escaping zapytań Lucene występują 2–3 razy ([musicbrainz.py:99](../src/music_catalog_manager/services/musicbrainz.py:99), [musicbrainz.py:124](../src/music_catalog_manager/services/musicbrainz.py:124), [covers.py:35](../src/music_catalog_manager/services/covers.py:35)); dobre miejsce na wspólne funkcje.
- **Rozmiar klas UI:** `MainWindow` składa się z 7 mixinów i ~2 700 linii logiki UI, z bezpośrednimi zapytaniami SQL w widokach (`window.py:581`, `window.py:821`). Logikę zapisu tagów (`write_changes`, `write_pending`) warto przenieść do usługi testowalnej bez Qt.
- **Lint/typy:** ruff sprawdza tylko błędy składni; mypy obejmuje 4 pliki. Proponowane kroki: włączyć `F401`, `F841`, `B` (bugbear) i stopniowo rozszerzać mypy na `services/`.

## 5. Brakujące testy

1. Start okna z ≥30 000 utworów, zapisanym widokiem i sesją — kolejka musi zostać przywrócona; zamknięcie przed przywróceniem nie może skasować sesji (H1).
2. Kopia zapasowa, usunięcie folderu i czyszczenie biblioteki przy brakującym pliku w `artwork/` (H2), także dla kopii przenośnej.
3. MP3/WAV z ramkami `COMM` `iTunNORM`, `iTunSMPB` i komentarzem w innym języku: odczyt pokazuje tylko komentarz z pustym `desc`, zapis zachowuje pozostałe ramki (M1).
4. Edycja tagów z zapisem do pliku w trakcie odtwarzania: kolejka i pozycja zostają zachowane (M2).
5. Zmiana nazwy różniąca się tylko wielkością liter (L1).
6. Domyślny język Ustawień zgodny z językiem startowym dla angielskich ustawień regionalnych (L2).
7. Wyszukiwanie metadanych z nieprawidłowym MBID/ISRC w tagach (L3).
8. Wydajność monitora folderów: liczba wywołań `stat` i czas odpytania dla 50 000 plików; brak pełnego skanu przy starcie, jeśli nic się nie zmieniło (M3).
9. `store.edit()` dla usuniętego utworu zwraca czytelny błąd (L5).

## 6. Propozycje funkcji

Wersja 0.6.0 wdrożyła większość propozycji z poprzedniego audytu (inteligentne playlisty, sesje, ReplayGain, monitor folderów, kopie przenośne, rewizje playlist, pomijanie uszkodzonych plików). Poniższe propozycje są nowe.

| # | Funkcja | Problem użytkownika i działanie | Priorytet | Zakres zmian |
|---|---|---|---|---|
| 1 | Sprawdź i napraw profil | Brakujące okładki w cache, osierocone wpisy, nieaktualne kopie audio blokują operacje (H2). Narzędzie skanuje profil, pokazuje raport i po potwierdzeniu usuwa martwe odnośniki lub odtwarza okładki z plików audio. | MVP | Frontend: okno raportu; backend: kontrola spójności; baza: bez migracji; testy: brakujące pliki, osierocone wiersze. |
| 2 | Podgląd różnic katalog ↔ plik | Filtr „Zmiany do zapisania” nie pokazuje, co dokładnie się zmieni. Kolumny „w pliku / w katalogu” dla każdego pola i zapis tylko wybranych pól. | MVP | Frontend: widok diff; backend: odczyt tagów w workerze; baza: bez migracji; testy: częściowy zapis, MBID/ISRC. |
| 3 | Znajdź i zamień w tagach | Poprawianie pisowni wykonawców (raport „warianty pisowni”) wymaga dziś ręcznej edycji grup. Zamiana tekstu lub wyrażenia w wybranych polach z podglądem; akcja bezpośrednio z raportu jakości. | Ważne | Frontend: dialog i akcja w raporcie; backend: plan zmian przez `store.edit`; baza: bez migracji; testy: regex, cofanie jako jedna operacja. |
| 4 | Statystyki odsłuchań i ulubione | Brak informacji, czego się słucha. Licznik odtworzeń, data ostatniego odsłuchu, gwiazdka/ocena; nowe pola w regułach inteligentnych playlist („najczęściej słuchane”, „dawno niesłuchane”). | Ważne | Frontend: kolumny, akcja „ulubione”; backend: zapis zdarzeń z odtwarzacza; baza: **migracja schematu 3** (tabela `plays` lub kolumny); testy: migracja, kopie/przywracanie schematu 3. |
| 5 | Klawisze multimedialne i kontrolki systemowe Windows | Sterowanie muzyką wymaga przełączenia do okna. Obsługa klawiszy Play/Pause/Next oraz panelu multimediów Windows (SMTC) z tytułem i okładką. | Ważne | Frontend/backend: integracja z Windows (np. `winrt` lub globalne skróty Qt); baza: bez zmian; testy: ręczne + atrapa interfejsu. |
| 6 | Eksport playlisty na urządzenie | Przeniesienie listy na pendrive/telefon wymaga ręcznego kopiowania. Kopiuje pliki playlisty do wskazanego folderu z płaską lub albumową strukturą i zapisuje M3U ze ścieżkami względnymi; opcjonalnie limit rozmiaru. | Ważne | Frontend: kreator; backend: kopiowanie strumieniowe, kolizje nazw, kontrola miejsca; baza: bez zmian; testy: kolizje, brak miejsca, anulowanie. |
| 7 | Wyszukiwanie z operatorami i zapisane wyszukiwania | Pole wyszukiwania przeszukuje wszystko naraz. Składnia `artist:Queen year:>1990 format:flac` kompilowana do tych samych bezpiecznych reguł co inteligentne playlisty; zapis jako playlista inteligentna jednym kliknięciem. | Ważne | Frontend: podpowiedzi składni; backend: parser → `compile_rules`; baza: bez zmian; testy: parser, brak SQL injection. |
| 8 | Organizacja plików według szablonu folderów | Kolekcja z różnych źródeł ma chaotyczną strukturę katalogów. Przenoszenie do `{albumartist}/{album}/{track:02} {title}` z obowiązkowym podglądem, wykrywaniem kolizji, przenoszeniem `folder.jpg` i dziennikiem do cofnięcia. | Później | Frontend: podgląd drzewa; backend: rozszerzenie `rename` o zmianę katalogu, transakcja i rollback; baza: dziennik operacji; testy: kolizje, długie ścieżki, przerwanie. |

Funkcje wymagające migracji schematu (4) należy zaprojektować osobno i zatwierdzić przed wdrożeniem.

## 7. Plan działania

1. **Ochrona danych użytkownika:** H1 (sesja) i H2 (brakujące okładki) — najpierw testy reprodukujące (punkty 1–2 z sekcji 5), potem poprawki. Następnie M1 (ramki COMM) z testem na realnym pliku iTunes.
2. **Odtwarzanie bez przerw:** M2 (zachowanie kolejki przy operacjach na plikach) i optymalizacja `session.load()`.
3. **Drobne poprawki:** L1–L5 — każda to kilka linii i jeden test.
4. **Wydajność:** M3 (monitor folderów), `library_cleanup.summary()` przez `root_id`.
5. **Jakość:** usunąć martwy kod i nieużywane importy, rozszerzyć reguły ruff (`F401`, `F841`, `B`), rozszerzać mypy na `services/`, wydzielić logikę zapisu tagów z `window.py`.
6. **Nowe funkcje:** najpierw 1–2 (bezpośrednio wspierają naprawy), potem 3, 5, 6, 7; funkcja 4 po decyzji o migracji schematu; 8 na końcu.

W audycie nie wdrożono powyższych zmian. Reprodukcje wykonano na tymczasowych profilach poza repozytorium; prawdziwego profilu użytkownika nie dotykano.

## 8. Status napraw (27.11.2026, ten sam dzień)

Wszystkie pozycje H1, H2, M1–M3 i L1–L5 naprawiono z testami regresyjnymi w `tests/test_audit_2026_11_27.py`. Wdrożono funkcje 1–8 z sekcji 6 (funkcja 5 bez panelu multimediów Windows/SMTC — wymagałby nowej zależności; są globalne klawisze multimedialne), testy w `tests/test_new_features.py`. Schemat bazy podniesiono do 3 po akceptacji użytkownika.

Weryfikacja: `pytest` 135 passed (offscreen); `ruff` (dodane F401/F811) i `mypy` (12 plików) bez uwag; `scripts/release.py --check` OK; test dymny aplikacji na nowym profilu zgłasza schemat 3.

Uwaga: `tests/test_playback.py::test_missing_file_and_double_click` zawiesza się w `QTest.qWait` przy uruchomieniu całego `test_playback.py` — również na niezmienionym commicie `ae0a41b`, więc to istniejąca niestabilność środowiska multimediów, nie skutek tych zmian. Pojedynczo test przechodzi. Wersji aplikacji (0.6.0) nie zmieniono; przed wydaniem zalecana 0.7.0 / MSIX 1.7.0.0.
