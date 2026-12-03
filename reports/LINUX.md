# Wersja Linux — 2026-12-03

Cel: przygotowanie istniejącej aplikacji 0.8.0 na Linux Mint 22.x / Ubuntu 24.04 x86_64.
Zachowano architekturę: Qt/PySide6 → usługi Pythona → SQLite i pliki lokalne.
Nie wymaga dodatkowego serwera, konta ani nowych integracji MCP.

Zmiany: profil zgodny z XDG, czcionka systemowa na Linuxie, identyfikator desktop,
limit bajtów UTF-8 przy generowaniu nazw, budowanie folderu przenośnego i pakietu
Debian/Ubuntu, skrót menu, osobny lockfile Linuxa i workflow CI.
Otwieranie folderu przez QDesktopServices było już zaimplementowane.
Test kolizji plików poprawiono, aby nie zakładał kolejności odczytu katalogu.

Artefakty: `dist/linux/`, skrypt: `scripts/build_linux.py`, instrukcja: `docs/LINUX.md`.
Inwentarz licencji powstaje z bibliotek faktycznie zainstalowanych w środowisku
Linuxa; nie zastępuje istniejącego inwentarza Windows w drzewie źródeł.

Weryfikacja:

- Testy Linuxa: **158 zaliczonych, 1 pominięty** (test junction Windows); `reports/pytest-linux.xml`.
- Ruff: poprawnie.
- mypy: poprawnie, 16 modułów objętych konfiguracją projektu.
- Start spakowanej aplikacji: offscreen oraz sesja X11 Linux Mint 22.3.
- Osiem formatów audio: WAV, MP3, FLAC, M4A, OGG, OPUS, WMA i AIFF.
  Dekodowanie i kolejka przeszły; wynik `reports/linux-playback.json`.
- Skanowanie, zapis tagów i okładek w siedmiu zapisywalnych formatach,
  kopia i przywracanie: `reports/linux-audio.json`.
- Globalne klawisze multimedialne pozostają funkcją Windows; Linux używa
  przycisków i skrótów w aplikacji. Brak MPRIS.

Testy audio wykorzystują syntetyczne pliki i nie potwierdzają fizycznego odsłuchu.
Instalacji systemowej `.deb` nie wykonano; zawartość pakietu jest sprawdzana
przez rozpakowanie i uruchomienie programu z osobnym profilem.
Brak testów na innych dystrybucjach, Waylandzie i czystej maszynie bez środowiska
programistycznego. Pakiet wymaga systemowych bibliotek wymienionych w `Depends`.
CI dodano, lecz nie uruchomiono go na GitHubie w ramach tej pracy.
