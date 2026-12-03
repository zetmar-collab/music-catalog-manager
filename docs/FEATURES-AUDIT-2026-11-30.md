# Music Catalog Manager 0.8.0 — zmiany po audycie 30.11.2026

Zmiany dotyczą bieżącego kodu źródłowego. Wcześniej pobrany instalator i uruchomiony program nie aktualizują się od samej zmiany repozytorium. Schemat bazy pozostaje **3**; nie dodano zależności.

## Poprawki

- Cofanie porządkowania wycofuje wykonane ruchy po błędzie/anulowaniu; konflikty pozostają do ponowienia. Nie zapewnia to transakcji systemu plików przy odcięciu zasilania.
- Usunięte playlisty i foldery nie pozostawiają wykonywalnych rewizji wskazujących na ponownie wykorzystane ID. Nowe rewizje sprawdzają wskazówki tożsamości plików. Starsze zapisy ID bez tożsamości są archiwizowane jako `playlist_revisions_legacy`, a nie automatycznie przywracane.
- Wyrażenia regularne pracują w osobnym procesie z limitem 2 s na wartość i możliwością anulowania. Start procesu ma osobny limit 10 s. Po przekroczeniu limitu uprość regułę i ponów podgląd.
- M4A poprawnie traktuje numery `1` i `1/0` jako równoważne; udany zapis usuwa oznaczenie oczekującej zmiany, jeżeli wszystkie pola są zgodne.
- Odsłuch jest zaliczany po rzeczywistym czasie odtwarzania równym połowie długości lub 4 minutom. Przewinięcie i pauza nie dodają czasu. Czas już zaliczonego odsłuchu aktualizuje się podczas dalszego słuchania. Historyczne, wcześniej zawyżone dane nie są przeliczane ani usuwane.
- Skan usuwa nieaktualną okładkę pochodzącą z osadzonego obrazu, zachowując okładki ręcznie zapisane w cache.
- Edytor ma nazwy dostępności pól i walidację numerów przed zatwierdzeniem. Dialogi mieszczą się na ekranie również przy 200%, a większe formularze można przewijać.
- Narzędzia mają podmenu, menu kontekstowe zawiera operacje na utworach, a komunikaty rozróżniają typowe przyczyny błędów. Skanowanie odróżnia zakończenie od anulowania.
- Albumy są pobierane w tle i tworzone porcjami; pełne odczyty biblioteki nie powtarzają liczenia wyniku dla każdej strony.

## 1. Dodaj do istniejącej playlisty

Zaznacz utwory i wybierz **Narzędzia → Playlisty → Dodaj do playlisty** lub menu kontekstowe. Wskaż playlistę. Opcja pomijania utworów już obecnych obejmuje również powtórzenia w nowym zaznaczeniu. Bez tej opcji kolejność i powtórzenia zostają zachowane.

**Cofnij dodanie do playlisty** odwraca ostatnie dopisanie. Jeśli lista została później zmieniona, program nie nadpisze tych zmian; skorzystaj z historii wersji.

## 2. Zapisane widoki biblioteki

**Narzędzia → Widoki biblioteki → Zapisz widok biblioteki** zapamiętuje filtry, wyszukiwanie, grupowanie, sortowanie oraz układ i widoczność kolumn. Nazwij widok, np. „FLAC do opisania”. W **Zapisanych widokach biblioteki** możesz go zastosować lub usunąć. Zastąpienie istniejącej nazwy wymaga potwierdzenia.

## 3. Centrum napraw kolekcji

Wybierz **Narzędzia → Kopie i diagnostyka → Napraw kolekcję**. Przejrzyj problem i wybierz **Przejrzyj i napraw**:

- brakujące tagi i numeracja prowadzą do listy plików oraz istniejącego edytora z podglądem;
- brak okładki pozwala wskazać obraz;
- warianty wykonawcy otwierają „Znajdź i zamień”;
- niedostępny plik prowadzi do lokalizacji folderów.

Program nie zgaduje brakujących tytułów ani nie zmienia muzyki automatycznie. Zmiany w katalogu można cofnąć istniejącą funkcją cofania.

## 4. Konflikty plików

Przed kopiowaniem na urządzenie i porządkowaniem program pokazuje konflikty. Dla każdego wybierz **Pomiń ten plik** albo **Użyj nowej nazwy z numerem**. Kolejny podgląd pokazuje plan, który zatwierdzasz. Istniejące pliki nie są nadpisywane; identyczne pliki na urządzeniu pozostają pomijane. Nowa kolizja powstała po podglądzie nadal zatrzyma zapis danego celu.

## 5. Automatyczne kopie katalogu

**Narzędzia → Kopie i diagnostyka → Automatyczne kopie katalogu**. Funkcja jest domyślnie wyłączona. Po włączeniu wybierz folder, częstotliwość 1/6/12/24/168 godzin, liczbę kopii i limit miejsca.

Harmonogram działa **tylko podczas działania programu**. Zaległa kopia rozpoczyna się po starcie lub zwolnieniu aplikacji; nie przerywa aktywnego zadania. Kopia obejmuje bazę i okładki, **bez audio**. Usuwane są wyłącznie zweryfikowane kopie automatyczne o nazwach `auto-catalog-*.zip` w wskazanym folderze. Kopie ręczne i `before-*` pozostają. Po błędzie kolejna próba następuje nie wcześniej niż po 5 minutach. Stan i przyczynę ostatniego niepowodzenia znajdziesz w tym oknie.

Pełną kopię dostępnego audio wykonuje osobna **Przenośna kopia kolekcji**. Przywraca się ją do nowego folderu. Harmonogram z przenośnej kopii nie jest automatycznie uruchamiany na nowym komputerze.

## 6. Paleta poleceń

**Ctrl+K** otwiera wyszukiwanie poleceń. Wpisz nazwę po polsku lub angielsku, np. „playlista”, „kopia” lub „tag”. Wybierz wynik i naciśnij Enter. Przy operacjach wymagających zaznaczenia widoczna jest podpowiedź. Po zmianie języka skrót działa nadal jako pojedyncza komenda.

## 7. Zadania i raporty

**Narzędzia → Kopie i diagnostyka → Zadania i raporty** przechowuje do 100 ostatnich zadań. Widoczne są stan, sukcesy, błędy i szczegóły. **Tylko problemy** ukrywa udane zadania.

**Ponów nieudane pliki** jest dostępne dla zapisu tagów bez obrazów. Program pokazuje zakres i sprawdza tożsamość plików. Zmiana pliku wymaga ponownego podglądu. Przenoszenie, odtwarzanie kopii i inne operacje wymagają uruchomienia ich zwykłej ścieżki z nowym podglądem; nie są automatycznie wznawiane po awarii. Częściowe wyniki i anulowanie są zachowywane. Lista ponawiania jest ograniczona do 250 pozycji na zadanie.

## Granice weryfikacji

Testy używają oddzielnych profili oraz syntetycznych plików. Ręczny przegląd z Narratorem/NVDA, utrata zasilania, fizyczne odłączenie dysku i czysta maszyna Windows nadal wymagają odpowiednich warunków. Weryfikacja pakietu EXE nie jest publikacją w Microsoft Store.
