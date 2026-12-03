"""Profile repair, tag differences, find and replace, statistics, search syntax, device export, organization, media keys."""
import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from music_catalog_manager.services import (audio_backups, device_export, metadata, organize_files, profile_check,
    search_query, smart_playlists, stats, tag_diff, tag_replace)
from music_catalog_manager.services.artwork import cache_image
from music_catalog_manager.services.library import Library
from music_catalog_manager.services.scanner import scan


def image():
    data = io.BytesIO()
    Image.new('RGB', (8, 8), 'blue').save(data, 'PNG')
    return data.getvalue()


def catalog(store, tmp_path, audio_factory, names=('one.mp3', 'two.mp3')):
    root = tmp_path / 'music'
    for name in names:
        audio_factory(root / name)
    rid = store.add_root(root)
    scan(store, rid)
    return root, rid, sorted(store.tracks(), key=lambda r: r['path'])


def test_profile_check_recovers_and_cleans(store, tmp_path, audio_factory):
    root, rid, rows = catalog(store, tmp_path, audio_factory)
    metadata.write_safe(rows[0]['path'], {}, image())
    cached = cache_image(store, rows[0]['id'], image())
    cached.unlink()
    (store.cache / ('0' * 64 + '.jpg')).write_bytes(b'orphan')
    with store.connection() as db:
        db.execute("INSERT INTO audio_backups(track_id,original_path,backup_path,sha256) VALUES(?,?,?,?)",
                   (rows[1]['id'], rows[1]['path'], str(tmp_path / 'gone.mp3'), 'x'))
    stale = store.profile / 'tmpstale'
    stale.mkdir()
    os.utime(stale, (0, 0))
    report = profile_check.check(store)
    assert len(report['missing_artwork']) == 1 and len(report['orphan_cache']) == 1
    assert len(report['missing_audio_backups']) == 1 and report['stale_temporary'] == [str(stale)]
    result = profile_check.repair(store, report)
    assert result['recovered_artwork'] == 1 and result['removed_cache'] == 1
    assert result['removed_backup_records'] == 1 and result['removed_temporary'] == 1
    assert Path(result['backup']).is_file() and (store.cache / store.track(rows[0]['id'])['artwork']).is_file()
    assert audio_backups.entries(store) == []
    again = profile_check.check(store)
    assert not any(again.values())


def test_tag_diff_write_and_revert(store, tmp_path, audio_factory):
    root, rid, rows = catalog(store, tmp_path, audio_factory)
    store.edit([rows[0]['id']], {'title': 'Catalog title', 'genre': 'Jazz'})
    track = store.track(rows[0]['id'])
    diff, errors = tag_diff.differences([track])
    assert errors == [] and {d['field'] for d in diff} == {'title', 'genre'}
    title = [d for d in diff if d['field'] == 'title']
    from music_catalog_manager.services import tag_writer
    changes = tag_diff.group(title, 'catalog')
    assert tag_writer.write(store, [(track, changes[track['id']])], disk=True, copies=False, update_catalog=False) == []
    assert metadata.read(track['path'])['tags']['title'] == 'Catalog title'
    track = store.track(track['id'])
    assert track['dirty'] == 1
    rest, _ = tag_diff.differences([track])
    tag_diff.revert(store, rest)
    track = store.track(track['id'])
    assert track['tags']['genre'] == '' and track['dirty'] == 0
    assert store.undo()


def test_find_and_replace_literal_regex_and_undo(store, tmp_path, audio_factory):
    root, rid, rows = catalog(store, tmp_path, audio_factory)
    store.edit([rows[0]['id']], {'artist': 'The Beatles (1+1)'})
    store.edit([rows[1]['id']], {'artist': 'beatles'})
    tracks = store.tracks()
    literal = dict(field='artist', find='(1+1)', replace='$1 \\1', regex=False, case=False)
    plan = tag_replace.plan(tracks, literal)
    assert [p['after'] for p in plan] == ['The Beatles $1 \\1']
    whole = dict(field='artist', find='beatles', replace='The Beatles', whole=True)
    plan = tag_replace.plan(tracks, whole)
    assert len(plan) == 1 and plan[0]['before'] == 'beatles'
    regex = dict(field='artist', find=r'^the (\w+).*', replace=r'\1', regex=True)
    plan = tag_replace.plan(tracks, regex)
    assert tag_replace.apply(store, plan, 'artist') == 1
    assert store.track(rows[0]['id'])['tags']['artist'] == 'Beatles'
    assert store.undo() and store.track(rows[0]['id'])['tags']['artist'] == 'The Beatles (1+1)'
    with pytest.raises(ValueError):
        tag_replace.compile_rule(dict(field='artist', find='(', regex=True))
    with pytest.raises(ValueError):
        tag_replace.compile_rule(dict(field='path', find='x'))


def test_statistics_favorites_and_rules(store, tmp_path, audio_factory):
    root, rid, rows = catalog(store, tmp_path, audio_factory)
    stats.record_play(store, rows[1]['id'], 100)
    stats.record_play(store, rows[1]['id'], 100)
    stats.record_play(store, 999999, 5)
    stats.set_favorite(store, [rows[0]['id']])
    summary = stats.summary(store)
    assert summary['plays'] == 2 and summary['seconds'] == 200 and summary['favorites'] == 1
    assert summary['top_tracks'][0]['id'] == rows[1]['id']
    library = Library(store)
    page, _ = library.page(sort='plays', descending=True)
    assert page[0]['id'] == rows[1]['id'] and page[0]['plays'] == 2
    for rule, expected in [(dict(field='favorite', operator='equals', value='1'), rows[0]['id']),
                           (dict(field='plays', operator='greater', value='1'), rows[1]['id']),
                           (dict(field='days_since_played', operator='less', value='1'), rows[1]['id'])]:
        pid = smart_playlists.save(store, 'Rule', 'all', [rule])
        assert [r['id'] for r in library.page(playlist=pid)[0]] == [expected]
        smart_playlists.remove(store, pid)
    assert stats.threshold(600_000) == 240_000 and stats.threshold(100_000) == 50_000 and stats.threshold(0) is None


def test_search_syntax(store, tmp_path, audio_factory):
    root, rid, rows = catalog(store, tmp_path, audio_factory)
    store.edit([rows[0]['id']], {'artist': 'Queen', 'date': '1991-02-04'})
    store.edit([rows[1]['id']], {'artist': 'Queen', 'date': '1975'})
    stats.set_favorite(store, [rows[1]['id']])
    library = Library(store)
    assert library.page(query='artist:queen year:>1990')[1] == 1
    assert library.page(query='artist:"Queen" is:favorite')[1] == 1
    assert library.page(query='wykonawca:queen')[1] == 2
    assert search_query.parse('C:\\Music\\one')[0] == 'C:\\Music\\one'
    assert search_query.parse('unknown:value')[1] == []
    assert search_query.to_smart_playlist('artist:Queen')['rules'][0]['value'] == 'Queen'
    with pytest.raises(ValueError):
        search_query.to_smart_playlist('queen')


def test_device_export(store, tmp_path, audio_factory):
    root, rid, rows = catalog(store, tmp_path, audio_factory)
    store.edit([rows[0]['id']], {'artist': 'A/B', 'album': 'X', 'title': 'Song?', 'tracknumber': '3'})
    store.edit([rows[1]['id']], {'artist': 'A/B', 'album': 'X', 'title': 'Song?', 'tracknumber': '3'})
    tracks = [store.track(rows[0]['id']), store.track(rows[1]['id']), store.track(rows[0]['id'])]
    device = tmp_path / 'device'
    plan = device_export.plan(tracks, device, 'album', 'Trip')
    names = [f['relative'] for f in plan['files']]
    assert names[0] == 'A_B/X/03 Song_.mp3' and names[1] == 'A_B/X/03 Song_ (2).mp3' and plan['files'][2]['duplicate']
    result = device_export.execute(plan)
    assert result['copied'] == 2
    lines = Path(result['playlist']).read_text(encoding='utf-8').splitlines()
    assert lines[0] == '#EXTM3U' and len([line for line in lines if not line.startswith('#')]) == 3
    again = device_export.execute(device_export.plan(tracks[:1], device, 'album', 'Trip'))
    assert again['skipped'] == 1 and again['playlist'].endswith('Trip (new).m3u8')
    (device / 'A_B' / 'X' / '03 Song_.mp3').write_bytes(b'different')
    with pytest.raises(FileExistsError):
        device_export.execute(device_export.plan(tracks[:1], device, 'album', 'Other'))


def test_organize_files_moves_undoes_and_rolls_back(store, tmp_path, audio_factory, monkeypatch):
    root, rid, rows = catalog(store, tmp_path, audio_factory, ('in/one.mp3', 'in/two.mp3'))
    (root / 'in' / 'folder.jpg').write_bytes(b'jpg')
    store.edit([rows[0]['id']], {'artist': 'Band', 'album': 'Live', 'title': 'Intro', 'tracknumber': '1'})
    store.edit([rows[1]['id']], {'artist': 'Band', 'album': 'Live', 'title': 'Outro', 'tracknumber': '2'})
    tracks = [store.track(r['id']) for r in rows]
    with pytest.raises(ValueError):
        organize_files.preview(tracks, organize_files.DEFAULT_TEMPLATE, tmp_path / 'outside', store.roots())
    with pytest.raises(ValueError):
        organize_files.preview(tracks, '../{title}', root, store.roots())
    plan = organize_files.preview(tracks, organize_files.DEFAULT_TEMPLATE, root, store.roots())
    assert len(plan['moves']) == 2 and len(plan['extras']) == 1
    calls = []
    original = organize_files.move
    def failing(source, destination):
        calls.append(source)
        if len(calls) == 2:
            raise OSError('disk error')
        return original(source, destination)
    monkeypatch.setattr(organize_files, 'move', failing)
    with pytest.raises(OSError):
        organize_files.execute(store, plan)
    monkeypatch.setattr(organize_files, 'move', original)
    assert (root / 'in' / 'one.mp3').is_file() and store.track(rows[0]['id'])['path'] == rows[0]['path']
    assert organize_files.execute(store, plan) == 2
    moved = store.track(rows[0]['id'])
    assert Path(moved['path']).name.lower() == '01 intro.mp3' and Path(moved['path']).is_file()
    assert (root / 'Band' / 'Live' / 'folder.jpg').is_file()
    assert organize_files.undo(store, organize_files.last_operation(store)) == 2
    assert (root / 'in' / 'one.mp3').is_file() and (root / 'in' / 'folder.jpg').is_file()
    assert store.track(rows[0]['id'])['path'] == rows[0]['path']
    assert organize_files.last_operation(store) is None


def test_media_keys_dispatch():
    from ctypes import wintypes, addressof
    from PySide6.QtWidgets import QApplication
    from music_catalog_manager.ui.media_keys import MediaKeys, WM_HOTKEY
    QApplication.instance() or QApplication([])
    calls = []
    class Playback:
        player = None
        def toggle(self): calls.append('toggle')
        def next(self): calls.append('next')
        def previous(self): calls.append('previous')
        def stop(self): calls.append('stop')
    class Window:
        playback = Playback()
    keys = MediaKeys(Window())
    keys.registered = [1, 2, 3, 4]
    for identifier in (1, 2, 3, 4):
        msg = wintypes.MSG(message=WM_HOTKEY, wParam=identifier)
        assert keys.nativeEventFilter(b'windows_generic_MSG', addressof(msg)) == (True, 0)
    assert calls == ['toggle', 'next', 'previous', 'stop']
    other = wintypes.MSG(message=0x0100, wParam=1)
    assert keys.nativeEventFilter(b'windows_generic_MSG', addressof(other)) == (False, 0)
    keys.registered = []


def test_backup_of_schema_3_keeps_statistics(store, tmp_path, audio_factory):
    from music_catalog_manager.services import backup
    root, rid, rows = catalog(store, tmp_path, audio_factory)
    stats.record_play(store, rows[0]['id'], 10)
    stats.set_favorite(store, [rows[0]['id']])
    backup.create(store, tmp_path / 'copy.zip')
    with zipfile.ZipFile(tmp_path / 'copy.zip') as archive:
        assert json.loads(archive.read('manifest.json'))['schema'] == 1
    with store.connection() as db:
        db.execute('DELETE FROM plays')
    backup.restore(store, tmp_path / 'copy.zip')
    assert stats.summary(store)['plays'] == 1 and store.track(rows[0]['id'])['favorite'] == 1


def test_window_actions_for_new_features(store, tmp_path, audio_factory, monkeypatch):
    import time
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox
    from music_catalog_manager.ui.window import MainWindow
    QApplication.instance() or QApplication([])
    def wait(predicate):
        deadline = time.monotonic() + 8
        while not predicate() and time.monotonic() < deadline:
            QTest.qWait(10)
        assert predicate()
    root, rid, rows = catalog(store, tmp_path, audio_factory)
    store.set_setting('media_keys', False)
    store.set_setting('language', 'en')
    window = MainWindow(store)
    try:
        wait(lambda: not window.loading_library and window.model.rowCount() == 2)
        labels = {a.text() for a in window.command_actions}
        for name in ('Check and repair profile', 'Compare catalog and files', 'Find and replace in tags',
                     'Listening statistics', 'Copy to device', 'Organize files into folders'):
            assert name in labels
        window.table.selectRow(0)
        window.toggle_favorite()
        wait(lambda: not window.loading_library and any(r.get('favorite') for r in window.model.rows))
        messages = []
        monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args[2]))
        window.profile_check_dialog()
        wait(lambda: window.worker is None and bool(messages))
        assert messages[-1] == 'No problems found.'
        window.search.setText('is:favorite')
        wait(lambda: not window.loading_library and window.model.rowCount() == 1)
        monkeypatch.setattr('PySide6.QtWidgets.QInputDialog.getText', lambda *args, **kwargs: ('Favorites', True))
        window.save_search_as_smart_playlist()
        assert smart_playlists.lists(store)[0]['rules'][0]['field'] == 'favorite'
        bar = window.playback
        class Player:
            def duration(self): return 10_000
        bar.queue, bar.current, bar.player, bar.counted = [rows[0]], 0, Player(), False
        now = [0.0]
        monkeypatch.setattr(stats.time, 'monotonic', lambda: now[0])
        bar.listening = stats.ListeningClock()
        bar.listening.tick(True)
        bar.stats_track = rows[0]['id']
        bar.count_play(9_000)  # Seeking alone is not a play.
        assert stats.summary(store)['plays'] == 0
        now[0] = 5
        bar.count_play(5_000)
        now[0] = 9
        bar.count_play(9_000)
        assert stats.summary(store)['plays'] == 1
        bar.player, bar.queue, bar.current = None, [], -1
    finally:
        window.close()


def test_organize_undo_rejects_untrusted_records(store, tmp_path, audio_factory):
    from music_catalog_manager.services import backup
    root, rid, rows = catalog(store, tmp_path, audio_factory, ('in/one.mp3',))
    outside = tmp_path / 'outside.txt'
    outside.write_text('keep')
    forged = dict(id='x', moves=[(rows[0]['id'], str(tmp_path / 'stolen.mp3'), rows[0]['path'])],
                  extras=[(str(tmp_path / 'elsewhere.txt'), str(outside))])
    with pytest.raises(ValueError):
        organize_files.undo(store, forged)
    assert outside.read_text() == 'keep' and Path(rows[0]['path']).is_file()
    store.edit([rows[0]['id']], {'artist': 'Band', 'album': 'Live', 'title': 'Intro'})
    plan = organize_files.preview([store.track(rows[0]['id'])], organize_files.DEFAULT_TEMPLATE, root, store.roots())
    organize_files.execute(store, plan)
    record = organize_files.last_operation(store)
    tampered = dict(record, extras=[(str(outside.with_name('x.txt')), str(outside))])
    with pytest.raises(ValueError):
        organize_files.undo(store, tampered)
    backup.create(store, tmp_path / 'copy.zip')
    backup.restore(store, tmp_path / 'copy.zip')
    assert organize_files.last_operation(store) is None
