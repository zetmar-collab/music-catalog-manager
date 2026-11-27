"""Regressions for the 27 November 2026 audit."""
import io
import time
import zipfile

from mutagen import id3
from PIL import Image
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from music_catalog_manager.services import backup, library_cleanup, metadata, portable_backup, session
from music_catalog_manager.services.artwork import cache_image
from music_catalog_manager.services.scanner import scan
from music_catalog_manager.ui.window import MainWindow


def wait(predicate, seconds=8):
    deadline = time.monotonic() + seconds
    while not predicate() and time.monotonic() < deadline:
        QTest.qWait(10)
        time.sleep(0.001)
    assert predicate()


def png():
    data = io.BytesIO()
    Image.new('RGB', (8, 8), 'red').save(data, 'PNG')
    return data.getvalue()


def test_session_restore_survives_library_reload(store, tmp_path, audio_factory, monkeypatch):
    app = QApplication.instance() or QApplication([])
    for name in ('one', 'two', 'three'):
        audio_factory(tmp_path / 'music' / f'{name}.wav')
    scan(store, store.add_root(tmp_path / 'music'))
    rows = store.tracks()
    session.save(store, rows, 1, 0)
    store.set_setting('library_view', dict(options=dict(query='', filters={}, quick='', duplicates=False, playlist=None), group=0, group_value=''))
    original = session.load
    def slow(store, cancel=None):
        # Make the library page finish first: it used to cancel the session worker.
        time.sleep(0.8)
        return original(store, cancel)
    monkeypatch.setattr(session, 'load', slow)
    window = MainWindow(store)
    try:
        wait(lambda: window.session_worker is None and not window.loading_library)
        assert [r['id'] for r in window.playback.queue] == [r['id'] for r in rows]
        assert window.playback.current == 1
    finally:
        window.close()


def test_closing_during_restore_keeps_stored_session(store, tmp_path, audio_factory):
    app = QApplication.instance() or QApplication([])
    audio_factory(tmp_path / 'music' / 'one.wav')
    scan(store, store.add_root(tmp_path / 'music'))
    session.save(store, store.tracks(), 0, 0)
    window = MainWindow(store)
    window.playback.restore_pending = True
    window.playback.save_session()
    assert store.setting('playback_session')['queue']
    window.playback.restore_pending = False
    window.close()


def test_cancelled_session_load_raises(store, tmp_path, audio_factory):
    from threading import Event
    import pytest
    from music_catalog_manager.services.musicbrainz import Cancelled
    audio_factory(tmp_path / 'music' / 'one.wav')
    scan(store, store.add_root(tmp_path / 'music'))
    session.save(store, store.tracks(), 0, 0)
    cancel = Event()
    cancel.set()
    with pytest.raises(Cancelled):
        session.load(store, cancel)


def test_missing_cache_image_does_not_block_backup_or_removal(store, tmp_path, audio_factory):
    audio_factory(tmp_path / 'music' / 'one.wav')
    root = store.add_root(tmp_path / 'music')
    scan(store, root)
    track = store.tracks()[0]
    cache_image(store, track['id'], png()).unlink()
    manifest = backup.create(store, tmp_path / 'copy.zip')
    assert manifest['missing_artwork'] == 1
    with zipfile.ZipFile(tmp_path / 'copy.zip') as archive:
        assert not [n for n in archive.namelist() if n.startswith('artwork/')]
    # The live catalog keeps its reference; only snapshots drop it.
    assert store.track(track['id'])['artwork']
    portable_backup.create(store, tmp_path / 'collection.zip')
    backup.restore(store, tmp_path / 'copy.zip')
    assert store.track(track['id'])['artwork'] is None
    library_cleanup.remove(store, root)
    assert store.tracks() == []


def test_comment_write_keeps_described_id3_frames(tmp_path, audio_factory):
    path = audio_factory(tmp_path / 'one.mp3')
    tags = id3.ID3()
    tags.add(id3.COMM(encoding=3, lang='eng', desc='iTunNORM', text=[' 0000044E 00000000']))
    tags.add(id3.COMM(encoding=3, lang='eng', desc='iTunSMPB', text=[' 00000000 00000210']))
    tags.save(path)
    assert metadata.read(path)['tags']['comment'] == ''
    metadata.write_safe(path, {'comment': 'mine'})
    frames = {f.desc: f.text[0] for f in id3.ID3(path).getall('COMM')}
    assert frames == {'iTunNORM': ' 0000044E 00000000', 'iTunSMPB': ' 00000000 00000210', '': 'mine'}
    assert metadata.read(path)['tags']['comment'] == 'mine'
    metadata.write_safe(path, {'comment': ''})
    assert {f.desc for f in id3.ID3(path).getall('COMM')} == {'iTunNORM', 'iTunSMPB'}


def test_file_operation_keeps_queue(store, tmp_path, audio_factory):
    from music_catalog_manager.ui.playback import PlaybackBar
    app = QApplication.instance() or QApplication([])
    for name in ('one', 'two'):
        audio_factory(tmp_path / 'music' / f'{name}.wav')
    scan(store, store.add_root(tmp_path / 'music'))
    rows = store.tracks()
    bar = PlaybackBar(store, lambda: [], lambda: rows)
    bar.queue, bar.current = list(rows), 1
    bar.set_busy(True)
    assert bar.queue == [] and bar.busy
    bar.save_session()
    assert len(store.setting('playback_session')['queue']) == 2
    bar.set_busy(False)
    assert [r['id'] for r in bar.queue] == [r['id'] for r in rows] and bar.current == 1
    # A replaced catalog must not resume unrelated files with reused IDs.
    bar.set_busy(True)
    with store.connection() as db:
        db.execute("UPDATE tracks SET path='elsewhere', file_key='other' WHERE id=?", (rows[0]['id'],))
    bar.set_busy(False)
    assert [r['id'] for r in bar.queue] == [rows[1]['id']] and bar.current == 0
    bar.close()


def test_case_only_rename_changes_file_name(store, tmp_path, audio_factory):
    from music_catalog_manager.services import rename
    audio_factory(tmp_path / 'music' / 'song.wav')
    scan(store, store.add_root(tmp_path / 'music'))
    track = store.tracks()[0]
    track['tags']['title'] = 'Song'
    rename.execute(store, rename.preview([track], '{title}'))
    assert [p.name for p in (tmp_path / 'music').iterdir()] == ['Song.wav']
    assert store.track(track['id'])['available']


def test_settings_language_default_matches_startup(monkeypatch):
    from music_catalog_manager.ui import window
    monkeypatch.setattr(window.locale, 'getlocale', lambda: ('English_United States', '1252'))
    assert window.default_language() == 'en'
    monkeypatch.setattr(window.locale, 'getlocale', lambda: ('Polish_Poland', '1250'))
    assert window.default_language() == 'pl'


def test_invalid_mbid_falls_back_to_text_search(tmp_path):
    import httpx
    from music_catalog_manager.services.musicbrainz import MusicBrainz
    seen = []
    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(200, json={'recordings': []})
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        client = MusicBrainz(tmp_path, 'test@example.org', client=http)
        assert client.search({'title': 'X', 'musicbrainz_recordingid': 'not-a-uuid', 'musicbrainz_albumid': 'bad'}) == []
    assert 'query=' in seen[0]


def test_old_http_cache_is_pruned(tmp_path):
    import os
    from music_catalog_manager.services.musicbrainz import MusicBrainz
    cache = tmp_path / 'http-cache'
    cache.mkdir()
    (cache / 'old').write_bytes(b'{}')
    (cache / 'new').write_bytes(b'{}')
    os.utime(cache / 'old', (0, 0))
    MusicBrainz(tmp_path, 'test@example.org').close()
    assert [p.name for p in cache.iterdir()] == ['new']


def test_folder_filter_and_missing_track_edit(store, tmp_path, audio_factory):
    import pytest
    from music_catalog_manager.services.library import Library
    for name in ('A/one.wav', 'A/CD2/two.wav', 'B/three.wav'):
        audio_factory(tmp_path / 'music' / name)
    scan(store, store.add_root(tmp_path / 'music'))
    one = next(r for r in store.tracks() if r['path'].endswith('one.wav'))
    from pathlib import Path
    rows, count = Library(store).page(filters={'directory': str(Path(one['path']).parent)})
    assert count == 2
    with pytest.raises(KeyError):
        store.edit([999999], {'title': 'x'})


def test_first_watch_poll_compares_with_catalog(store, tmp_path, audio_factory):
    from music_catalog_manager.services import folder_watch
    for name in ('A/one.wav', 'B/two.wav'):
        audio_factory(tmp_path / 'music' / name)
    rid = store.add_root(tmp_path / 'music')
    scan(store, rid)
    roots = store.roots()
    _, changed, _ = folder_watch.snapshot(roots, folder_watch.from_catalog(store, roots), catalog=True)
    assert changed == {}
    audio_factory(tmp_path / 'music' / 'B' / 'new.wav')
    _, changed, _ = folder_watch.snapshot(roots, folder_watch.from_catalog(store, roots), catalog=True)
    assert [p.lower().endswith('b') for p in changed[rid]] == [True]


def downgrade_to_v2(store):
    with store.connection() as db:
        db.executescript('DROP TABLE plays; ALTER TABLE tracks DROP COLUMN favorite; PRAGMA user_version=2;')


def test_schema_3_upgrade_keeps_backup_and_old_backups_restore(tmp_path, audio_factory):
    from music_catalog_manager.database.store import Store
    audio_factory(tmp_path / 'music' / 'one.wav')
    store = Store(tmp_path / 'p')
    scan(store, store.add_root(tmp_path / 'music'))
    old_backup = tmp_path / 'v2.zip'
    downgrade_to_v2(store)
    upgraded = Store(tmp_path / 'p')
    safety = list(upgraded.profile.glob('before-schema-3-*.zip'))
    assert len(safety) == 1
    with upgraded.connection() as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == 3
        assert db.execute('SELECT favorite FROM tracks').fetchone()[0] == 0
    # A genuine v2 database (created by the v2 migration steps) restores and is upgraded.
    import sqlite3
    from contextlib import closing
    from music_catalog_manager.database.store import apply_migrations
    v2 = tmp_path / 'v2profile'
    v2.mkdir()
    with closing(sqlite3.connect(v2 / 'library.sqlite')) as db:
        apply_migrations(db, 0, 2)
        db.execute("INSERT INTO settings VALUES('marker','1')")
        db.commit()
    legacy = Store.__new__(Store)
    legacy.profile, legacy.cache, legacy.path = v2, v2 / 'artwork', v2 / 'library.sqlite'
    legacy.cache.mkdir()
    backup.create(legacy, old_backup)
    backup.restore(upgraded, old_backup)
    assert upgraded.setting('marker') == 1
    with upgraded.connection() as db:
        assert db.execute('PRAGMA user_version').fetchone()[0] == 3
