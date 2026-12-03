# Wdrożenie audytu z 30.11.2026

Źródło zakresu: `AUDIT-2026-11-30.md`. Wdrożono poprawki B1–B6, usprawnienia U1–U4, zalecenia dotyczące wydajności/dokumentacji oraz siedem opisanych funkcji. Zmiany dotyczą źródeł 0.7.0. Raport pierwotnego audytu pozostaje zapisem stanu sprzed napraw.

## Kolejność i stan

| Etap | Wynik |
|---|---|
| B1: cofanie plików | Rollback ruchów po błędzie i anulowaniu, również dla folder.jpg. Nierozwiązane konflikty zachowują zapis cofania; komunikat wskazuje możliwość ponowienia. |
| B2: rewizje playlist | Usuwanie nieaktualnych odwołań, kontrola tożsamości pliku, archiwizacja starszego formatu. Usuwanie playlist/folderów unieważnia powiązane cofanie dopisania. |
| B3: regex | Osobny proces spawn, limit 2 s na wartość, kontrola anulowania, freeze_support i diagnostyka pakietu EXE. Zatwierdzanie zamiany też obsługuje anulowanie. |
| B4: M4A | Wspólna normalizacja numerów przy porównaniu i ustalaniu dirty. |
| B5: statystyki | Czas monotoniczny w stanie Playing, bez zaliczania przewinięcia i pauzy; aktualizowanie czasu po przekroczeniu progu. |
| B6: okładki | Usuwanie osieroconego powiązania source=embedded po ponownym odczycie bez obrazu; ręczne okładki zostają. |
| U1: dostępność | Nazwy i opisy pól edytora dla QAccessible; walidacja numeracji przed zamknięciem formularza. |
| U2: skalowanie | Wspólne dialogi dopasowują rozmiar i ramkę do ekranu; duże formularze przewijają treść z dostępnymi przyciskami. |
| U3: informacja zwrotna | Rozróżnienie typowych przyczyn błędów, zachowanie typu wyjątku workera, podsumowanie zapisów i osobny komunikat anulowanego skanu. |
| U4: nawigacja | Podmenu Narzędzi, krótsze menu kontekstowe, wspólny rejestr poleceń i Ctrl+K. |
| Wydajność | Albumy w Workerze, elementy z ikonami porcjami po 40; Library.all bez ponawiania COUNT na każdej stronie. |
| Dokumentacja | README i architektura oddzielają źródła 0.7.0 od historii 0.6.0; aktualna pomoc PL/EN i opis rodzajów kopii. |

## Siedem funkcji

1. **Dodaj zaznaczone do istniejącej playlisty:** wybór listy, opcjonalna deduplikacja, kolejność/powtórzenia, cofanie z ochroną późniejszych edycji.
2. **Zapisane widoki:** nazwane filtry, wyszukiwanie, grupowanie, sortowanie i układ kolumn; stosowanie, potwierdzane zastąpienie i usunięcie.
3. **Centrum napraw kolekcji:** przejście od raportu jakości do właściwych plików, edytora z podglądem, obrazu, poprawiania wariantów wykonawcy lub folderów.
4. **Rozwiązywanie konfliktów:** osobna decyzja pomiń/nowa nazwa dla każdego konfliktu eksportu lub organizacji, następnie końcowy podgląd, bez nadpisywania istniejącego pliku.
5. **Automatyczne kopie katalogu:** opt-in, odstęp i folder, liczba kopii i limit miejsca, stan ostatniej próby, ponowienie po błędzie. Retencja wymaga właściwej nazwy, znacznika purpose=automatic_catalog i walidacji archiwum. Ręczna kopia o podobnej nazwie jest chroniona.
6. **Paleta Ctrl+K:** wyszukiwanie nazw PL/EN i synonimów, obsługa Enter i informacja o wymaganym zaznaczeniu.
7. **Zadania i raporty:** maksymalnie 100 wyników, statusy częściowe/anulowane/przerwane, liczby i szczegóły, filtr problemów oraz potwierdzane ponawianie nieudanych zapisów tagów po sprawdzeniu tożsamości.

## Weryfikacja

- Pełny zestaw: **156 passed in 63.77s**. Log: `build/audit-final-tests.log`, JUnit: `build/audit-final-tests.xml`.
- Po dopracowaniu retencji i ostatnich przypadków brzegowych: **37 passed in 9.65s** w testach skupionych na audycie, nowych funkcjach i kopiach (`build/audit-focused.log`).
- Ruff: poprawny; mypy: poprawny, zakres rozszerzony z 12 do **16 usług**; `scripts/release.py --check`: poprawny.
- Regresje obejmują anulowanie i błąd undo, retry konfliktów, ponowne użycie ID, stare rewizje, timeout regexu, realny zapis M4A, czas odtwarzania, usunięcie okładki, dodawanie do playlisty, zapisane widoki, ochronę plików przy kolizjach, retencję, raporty i dostępność.
- Natywne podglądy biblioteki i dziesięciu dialogów przy 100%, 150%, 200%; sprawdzane są całe ramki względem dostępnego ekranu. Pliki: `build/ui-review/1/`, `1.5/`, `2/`.
- Testowy pakiet PyInstaller w `build/audit-dist/MusicCatalogManager/`; diagnostyka frozen regex potwierdza poprawną zamianę i timeout. Test startu potwierdza widoczne okno, schemat 3, pomoc PL/EN i poprawnie załadowane zasoby. Odcisk źródeł EXE jest zgodny z repozytorium: `60802b1216007f93fe49427fb17ac95e5a62cb87ee010b30edcd4595ac3264d4`. Wyniki: `build/audit-frozen-final/`. Nie modyfikowano wcześniejszych wydań w `dist` ani nie publikowano instalatora/Store.
- Pomiar syntetycznej bazy 50 000 utworów i 2500 albumów: zapytanie albumów **0,080 s**, przejście całej biblioteki **5,376 s**, strona wyszukiwania **0,122 s**. Wyniki: `build/audit-performance.json`. To nie jest pomiar skanowania rzeczywistych plików ani renderowania 2500 okładek.
- `git diff --check`: bez błędów. Bez nowych zależności i bez zmiany schematu SQLite 3.

## Instrukcja i granice

Pełna instrukcja: `docs/FEATURES-AUDIT-2026-11-30.md`; pomoc PL/EN jest dołączana do aplikacji.

Automatyczne kopie działają wyłącznie, gdy program jest uruchomiony, i obejmują katalog/okładki, bez audio. Pełne dostępne audio obejmuje osobna kopia przenośna. Harmonogram jest domyślnie wyłączony.

Ponawianie z centrum zadań obejmuje zapisy tagów bez obrazów, do 250 nieudanych pozycji na zadanie. Inne operacje wymagają nowego podglądu; nie wznawia się automatycznie przerwanych ruchów. Historyczne statystyki nie zostały usunięte ani przeliczone. Rewizje o niezgodnych wskazówkach tożsamości pomijają dane pliki.

Testy używały profili tymczasowych i plików syntetycznych. Nie wykonywano migracji ani napraw na rzeczywistej kolekcji użytkownika. Ręczny przegląd Narratorem/NVDA, odcięcie zasilania, fizyczne odłączenie dysku, czysta maszyna Windows i certyfikacja Store nadal wymagają właściwego środowiska. Nie uznano tych kontroli za wykonane.
