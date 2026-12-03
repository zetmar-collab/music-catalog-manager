# Historia zmian

## 0.8.0 — 2026-11-30

- Audyt B1–B6: rollback cofania, bezpieczne rewizje playlist, limit czasu i anulowanie regexów, normalizacja M4A, rzeczywisty czas odsłuchu i usuwanie nieaktualnych osadzonych okładek.
- UX U1–U4: nazwy dostępności pól, walidacja numeracji przed zamknięciem edytora, dopasowanie dialogów do ekranu, komunikaty błędów, pogrupowane Narzędzia i krótsze menu kontekstowe.
- Dodawanie do istniejącej playlisty, opcjonalne pomijanie powtórzeń i cofnięcie.
- Nazwane widoki filtrów, sortowania i kolumn; centrum napraw kolekcji.
- Podgląd kolizji eksportu/porządkowania z pomijaniem lub nową nazwą dla każdego konfliktu.
- Automatyczne kopie katalogu podczas działania programu, wybór folderu, limit miejsca i retencja własnych kopii automatycznych.
- Paleta poleceń Ctrl+K oraz zadania/raporty z filtrem problemów i jawnym ponawianiem nieudanych zapisów tagów.
- Albumy ładowane w tle i renderowane porcjami; pełny eksport nie ponawia COUNT na każdej stronie.
- Schemat bazy nadal 3; brak nowych zależności. Szczegóły i granice: docs/FEATURES-AUDIT-2026-11-30.md.

## Wcześniejsze zmiany po 0.6.0

Poprawki z audytu 27.11.2026 (reports/CODE-AUDIT-2026-11-27.md):

- Sesja odtwarzania nie jest już anulowana przez ładowanie biblioteki przy starcie ani nadpisywana pustą kolejką przy zamknięciu.
- Brakujący obraz w cache okładek nie blokuje kopii zapasowych, kopii przenośnych, usuwania folderu ani czyszczenia biblioteki.
- Zapis komentarza MP3/WAV/AIFF zachowuje ramki COMM z opisem (iTunNORM, iTunSMPB); odczyt pokazuje tylko komentarz użytkownika.
- Operacje na plikach zatrzymują odtwarzanie, ale zachowują kolejkę i pozycję.
- Monitor folderów porównuje dysk z katalogiem zamiast pełnego skanu przy starcie; odstęp sprawdzania w Ustawieniach (domyślnie 2 min).
- Zmiana nazwy różniąca się tylko wielkością liter, domyślny język Ustawień, wyszukiwanie przy błędnym MBID, „Odtwórz folder” (folder na dysku), czytelny błąd edycji usuniętego utworu, czyszczenie cache HTTP.

Nowe funkcje:

- Schemat bazy 3: ulubione i statystyki odsłuchań (kolumny, okno statystyk, reguły inteligentnych playlist). Kopia `before-schema-3-*.zip` przed migracją; przywracanie kopii ze schematem 1–3.
- Wyszukiwanie z operatorami (`artist:`, `year:>1990`, `is:favorite`…) i zapis wyszukiwania jako inteligentnej playlisty.
- Porównanie katalogu z plikami pole po polu, z zapisem wybranych pól do plików albo przejęciem wartości z plików.
- Znajdź i zamień w tagach (tekst, cała wartość, wyrażenia regularne) z podglądem i cofnięciem; „Popraw pisownię” w raporcie jakości.
- Sprawdź i napraw profil: brakujące i nieużywane okładki, wpisy brakujących kopii audio, stare foldery tymczasowe.
- Kopiowanie playlisty lub zaznaczenia na urządzenie z playlistą M3U8.
- Porządkowanie plików w foldery według szablonu z podglądem, wycofaniem przy błędzie i cofnięciem.
- Globalne klawisze multimedialne Windows (można wyłączyć w Ustawieniach).
- Jakość: logika zapisu tagów w usłudze bez Qt, usunięty martwy kod, Ruff z F401/F811, mypy obejmuje nowe usługi.

## 0.6.0 — 2026-11-13

- Weryfikacja struktury i JSON bazy oraz przygotowanie przywracania przed podmianą aktywnego pliku.
- Stała własność zagnieżdżonych folderów i atomowy zapis folder.jpg.
- Poprawna tożsamość albumu, kolejność płyt i kontrola wszystkich 13 zapisywalnych pól.
- CSV zabezpieczony przed formułami, pojedyncze zapytanie playlist i operacje kolejki/ZIP w tle; kopie strumieniowe obejmują używane okładki.
- Jawne polecenia odtwarzania albumu/folderu, dodawania i odtwarzania następnego; opcjonalne pomijanie błędnych utworów.
- Sesja z kolejką, pozycją i widokiem, monitorowanie folderów, inteligentne playlisty, podgląd i wersje importów.
- Przenośna kolekcja z audio, przywracanie do nowego folderu, potwierdzana retencja kopii i odczyt ReplayGain.
- Jedno źródło wersji, kontrola odcisku kodu w EXE przed MSIX, CI, Ruff i stopniowe typowanie usług.
- Bez zmiany schematu 2. Instrukcje PL/EN: docs/FEATURES-0.6.0.md i pomoc F1.

## 0.5.1 — 2026-11-04

- Odtwarzanie nowo wybranego albumu lub folderu zastępuje kolejkę poprzedniego widoku, obejmując wszystkie strony wyników.
- Automatyczne przejście do następnego nagrania po zakończeniu obsługi EndOfMedia w Qt.
- Stop, zmiana nagrania i zwolnienie odtwarzacza anulują oczekujące przejście.
- Zachowanie powtarzania utworu i kolejki oraz kolejnych identycznych plików w playliście.
- MSIX 1.5.1.0 zawiera aplikację 0.5.1.

## 0.5.0 — 2026-10-27

- Usuwanie pojedynczego zarejestrowanego folderu i przypisanych do niego utworów z katalogu.
- Czyszczenie całej biblioteki: utwory, foldery, playlisty, historia i odnośniki, z zachowaniem preferencji.
- Podgląd zakresu, potwierdzenie i obowiązkowa automatyczna kopia katalogu przed usunięciem.
- Transakcyjne usuwanie powiązań; brak zmian w muzyce i kopiach oryginalnego audio na dysku.
- Reset filtrów i kolejki odtwarzania oraz aktualizacja pomocy PL/EN.
- Pakowanie MSIX x64 1.5.0.0 z tożsamością Microsoft Store: pakiet niepodpisany oraz testowy podpisany istniejącym certyfikatem systemowym, test instalacji i aktywacji.

## 0.4.0 — 2026-10-27

- Grupowanie i filtrowanie według playlisty z kolejnością i powtórzeniami wpisów.
- Wyszukiwanie playlist w folderze głównym i podfolderach; wybór plików, opcjonalne skanowanie audio i raport importu.
- Import M3U/M3U8, PLS, WPL, XSPF; względne ścieżki, file URI, UTF-8/UTF-16 i starsze kodowanie Windows.
- Ponowny import aktualizuje listę rozpoznaną po ścieżce źródłowej; niezależne listy o tej samej nazwie nie są nadpisywane.
- Wyszukiwanie okładek po albumie i jego wykonawcy przez MusicBrainz/CAA, podglądy i wybór obrazu; MBID pozostaje opcją zaawansowaną.
- Widoczne polecenie wyboru JPEG/PNG z dysku, również bez internetu.
- Pomoc offline PL/EN w osobnych plikach HTML, menu Pomoc, przełącznik języka i F1.
- Schemat SQLite pozostaje 2.

## 0.3.0 — 2026-10-26

- Cofanie całych edycji zbiorczych, także po ponownym uruchomieniu; migracja SQLite 1 → 2.
- Rejestr kopii oryginalnych plików i przywracanie audio z weryfikacją SHA-256 oraz kopią bezpieczeństwa.
- Filtrowanie i sortowanie w SQLite, asynchroniczne strony po 250 rekordów, opóźnienie wyszukiwania i scalanie zapytań.
- Szybkie filtry, czyszczenie filtrów, wybór kolumn i zapamiętywany układ.
- Przeglądanie albumów z okładkami, widoki folderów i kopii oraz czytelniejsze szczegóły utworu.
- Playlisty z kolejnością i M3U/M3U8; widoczna kolejka, losowanie i powtarzanie utworu lub kolejki.
- Metadane całego albumu z wyborem wydania i podglądem dopasowań; odczyt tagów z nazwy pliku.
- Raport braków i spójności kolekcji, kandydaci podobnych nagrań według tagów i czasu.
- Lokalne porównanie audio (pierwsze 60 sekund, 2–20 utworów), wynik jako sugestia do weryfikacji.
- Poprawione sortowanie statusów, zapis folder.jpg raz na folder i anulowanie zmiany nazw/kopii.
- Modele tabeli i widoki funkcji wydzielone z głównego okna; testy regresji i pomiar 10/50/100 tys. rekordów.

## 0.2.0 — 2026-10-26

- Odtwarzanie lokalnych plików zapisanych w katalogu przez Qt Multimedia.
- Pasek: poprzedni, odtwarzanie/pauza, stop, następny, pozycja i zapamiętywana głośność.
- Dwuklik lub Enter uruchamia zaznaczony utwór; spacja steruje odtwarzaniem w tabeli.
- Kolejka zaznaczonych utworów albo aktualnie widocznej listy, z automatycznym przejściem do następnego.
- Zwalnianie pliku przed zapisem tagów, zmianą nazw, przywróceniem bazy i relinkowaniem.
- Testy dekodowania 8 formatów, błędów, sterowania i współpracy odtwarzania z edycją.

## 0.1.0 — 2026-10-26

- Pierwsza implementacja katalogu SQLite, skanowania w tle, edytora i filtrowania.
- Zapis tagów przez plik tymczasowy z weryfikacją, kopie audio i podgląd zmian nazw.
- Opcjonalne integracje MusicBrainz i Cover Art Archive.
- Sprawdzane kopie ZIP, przywracanie i relinkowanie folderów.
- PL/EN, motywy, oryginalna ikona, skrypty EXE i instalatora.
