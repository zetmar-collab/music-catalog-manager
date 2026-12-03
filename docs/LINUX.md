# Music Catalog Manager na Linuxie

Wersja 0.8.0 zachowuje interfejs Qt/PySide6, bazę SQLite i funkcje katalogowania,
edytowania tagów, playlist, okładek, odtwarzania i kopii zapasowych.

## Gotowa aplikacja

[Pobierz pakiety z GitHub Releases](https://github.com/zetmar-collab/music-catalog-manager/releases/tag/v0.8.0). Lokalnie są w `dist/linux/`:

- `music-catalog-manager_0.8.0_amd64.deb`: Linux Mint 22.x / Ubuntu 24.04 x86_64.
- `MusicCatalogManager-0.8.0-linux-x86_64.tar.gz`: przenośny folder z programem i bibliotekami.
- `SHA256SUMS`: sumy kontrolne pakietów.

Instalacja pakietu dodaje program do menu aplikacji:

```bash
sudo apt install ./dist/linux/music-catalog-manager_0.8.0_amd64.deb
music-catalog-manager
```

Bez instalacji i bez Pythona:

```bash
tar -xzf dist/linux/MusicCatalogManager-0.8.0-linux-x86_64.tar.gz
./MusicCatalogManager/MusicCatalogManager
```

Można również uruchomić `dist/linux/MusicCatalogManager/MusicCatalogManager`.
Cały folder programu musi pozostać razem. Pakiet używa bibliotek systemowych
Linuxa (glibc, X11/XCB, OpenGL i audio); nie jest uniwersalnym statycznym plikiem.
Został zbudowany na Linux Mint 22.3 z glibc 2.39. Starsze dystrybucje wymagają
osobnego buildu. Tryb przenośny może wymagać zainstalowania zależności Qt/XCB.

## Sprawdzenie wydania

Na Linux Mint 22.3: 158 testów zaliczonych, jeden test specyficzny dla Windows
pominięty. Sprawdzono start w X11 i dekodowanie ośmiu formatów audio.
Szczegóły: [raport Linux](../reports/LINUX.md).

## Dane użytkownika

Domyślny profil: `$XDG_DATA_HOME/music-catalog-manager`, a gdy zmienna nie jest
ustawiona na ścieżkę bezwzględną: `~/.local/share/music-catalog-manager`.
Program nie zapisuje biblioteki obok plików instalacyjnych. Usunięcie pakietu
nie usuwa profilu ani muzyki. Własny profil:

```bash
music-catalog-manager --profile "$HOME/Moja biblioteka"
```

Przeniesienie katalogu z Windows nie przenosi muzyki. Ścieżki Windows trzeba
zmienić w widoku Foldery, wskazując lokalizacje plików na Linuxie, i ponowić skan.
Przed przeniesieniem wykonaj kopię; nie współdziel jednocześnie jednego profilu
między systemami. Migracje bazy działają tak samo jak w wersji Windows.

Otwieranie lokalizacji używa domyślnego menedżera plików. Linux zachowuje
wielkość liter w ścieżkach; `Song.flac` i `song.flac` to odrębne pliki.
Globalne klawisze multimedialne są obecnie obsługiwane tylko na Windows.
Na Linuxie działają przyciski odtwarzacza i skróty Spacja/Enter w tabeli;
integracja MPRIS nie została dodana.

## Uruchomienie ze źródeł i budowanie

Wymagany Python 3.12 i pakiet systemowy `python3.12-venv`. Instalację zależności
systemowych wykonuje administrator. Na Ubuntu 24.04/Mint 22:

```bash
sudo apt install python3.12-venv ffmpeg libgl1 libegl1 libxkbcommon0 libdbus-1-3 \
  libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 \
  libxcb-xinerama0 libxcb-xkb1 libxkbcommon-x11-0 libasound2t64 libpulse0
python3.12 -m venv .venv-linux
.venv-linux/bin/python -m pip install -r requirements-linux-lock.txt
.venv-linux/bin/python -m pip install --no-build-isolation --no-deps -e .
.venv-linux/bin/python -m music_catalog_manager.main
```

Kontrole i budowanie:

```bash
.venv-linux/bin/python -m ruff check src tests scripts
.venv-linux/bin/python -m mypy
QT_QPA_PLATFORM=offscreen .venv-linux/bin/python -m pytest -q
.venv-linux/bin/python scripts/build_linux.py --deb
```

Bez `--deb` skrypt tworzy tylko folder i archiwum. `dpkg-deb` jest potrzebny
wyłącznie do pakietu Debian/Ubuntu. Skrypt sprawdza wersje, stempluje źródła,
zbiera licencje aktualnego środowiska do osobnego katalogu buildu, buduje program,
uruchamia test startu na jednorazowym profilu i zapisuje sumy SHA-256.

PyInstaller trzeba uruchomić na Linuxie; nie wykonuje kompilacji skrośnej
z Windows. Każda architektura procesora wymaga oddzielnego buildu.

Dokumentacja zależności:
[Qt dla Linuxa](https://doc.qt.io/qt-6/linux-requirements.html),
[ograniczenia pakowania PyInstaller](https://pyinstaller.org/en/stable/usage.html).
