"""Regressions for the complete 30 November audit implementation."""
from pathlib import Path
from threading import Event

import pytest

from music_catalog_manager.database.store import Store
from music_catalog_manager.services import (library_cleanup, metadata, organize_files,
    playlist_revisions, playlists, stats, tag_replace, tag_writer)
from music_catalog_manager.services.scanner import scan
from music_catalog_manager.services.musicbrainz import Cancelled


def collection(store, tmp_path, audio_factory):
    root = tmp_path / 'music'
    for name in ('a.wav', 'b.wav'):
        audio_factory(root / 'in' / name)
    rid = store.add_root(root)
    scan(store, rid)
    return root, rid, store.tracks()


def test_undo_cancellation_rolls_back_audio_and_cover(store, tmp_path, audio_factory):
    root, _, tracks = collection(store, tmp_path, audio_factory)
    (root / 'in' / 'folder.jpg').write_bytes(b'cover')
    plan = organize_files.preview(tracks, 'out/{title}', root, store.roots())
    organize_files.execute(store, plan)
    before = store.tracks()
    record = organize_files.last_operation(store)
    cancel = Event()
    with pytest.raises(Cancelled):
        organize_files.undo(store, record, cancel, lambda _: cancel.set())
    assert [t['path'] for t in store.tracks()] == [t['path'] for t in before]
    assert all(Path(t['path']).is_file() for t in before)
    assert (root / 'out' / 'folder.jpg').is_file()
    assert organize_files.last_operation(store) == record
    assert organize_files.undo(store, record) == 2
    assert (root / 'in' / 'folder.jpg').is_file()


def test_undo_conflict_can_be_retried(store, tmp_path, audio_factory):
    root, _, tracks = collection(store, tmp_path, audio_factory)
    organize_files.execute(store, organize_files.preview(tracks, 'out/{title}', root, store.roots()))
    conflict = Path(tracks[0]['path'])
    conflict.write_bytes(b'keep')
    assert organize_files.undo(store, organize_files.last_operation(store)) == 1
    assert organize_files.last_operation(store)
    assert conflict.read_bytes() == b'keep'
    conflict.unlink()
    assert organize_files.undo(store, organize_files.last_operation(store)) == 1
    assert organize_files.last_operation(store) is None


def test_undo_io_failure_restores_original_layout(store, tmp_path, audio_factory, monkeypatch):
    root, _, tracks = collection(store, tmp_path, audio_factory)
    organize_files.execute(store, organize_files.preview(tracks, 'out/{title}', root, store.roots()))
    before = store.tracks()
    record = organize_files.last_operation(store)
    original = organize_files.move
    calls = [0]
    def fail_second(source, destination):
        calls[0] += 1
        if calls[0] == 2:
            raise OSError('device disconnected')
        original(source, destination)
    monkeypatch.setattr(organize_files, 'move', fail_second)
    with pytest.raises(OSError):
        organize_files.undo(store, record)
    assert all(Path(t['path']).is_file() for t in before)
    assert organize_files.last_operation(store) == record


def test_playlist_revisions_never_follow_reused_ids(store, tmp_path, audio_factory):
    _, rid, tracks = collection(store, tmp_path, audio_factory)
    pid = playlists.save(store, 'Old', [tracks[0]['id']])
    with store.connection() as db:
        playlist_revisions.remember(db, pid, 'Old', [tracks[0]['id']])
    saved = playlist_revisions.revisions(store, pid)[0]
    library_cleanup.remove(store, rid)
    root = tmp_path / 'other'
    audio_factory(root / 'unrelated.wav')
    scan(store, store.add_root(root))
    assert playlist_revisions.restore(store, pid, saved) == 0
    assert playlist_revisions.revisions(store, pid)[0]['ids'] == []
    playlists.remove(store, pid)
    assert playlists.save(store, 'New', []) == pid
    assert playlist_revisions.revisions(store, pid) == []


def test_legacy_revision_is_archived_without_schema_change(store):
    store.set_setting('playlist_revisions', {'1': [dict(name='Old', ids=[1])]})
    reopened = Store(store.profile)
    assert playlist_revisions.revisions(reopened, 1) == []
    assert reopened.setting('playlist_revisions_legacy')['1'][0]['ids'] == [1]


def test_regex_budget_and_cancellation():
    tracks = [dict(id=1, path='test', tags=dict(title='a' * 29 + '!'))]
    rule = dict(field='title', find='(a+)+$', replace='x', regex=True)
    with pytest.raises(ValueError, match='timed out'):
        tag_replace.plan(tracks, rule)
    cancel = Event()
    cancel.set()
    with pytest.raises(Cancelled):
        tag_replace.plan(tracks, rule, cancel)


def test_replace_apply_cancel_keeps_one_undo_group(store, tmp_path, audio_factory):
    _, _, tracks = collection(store, tmp_path, audio_factory)
    cancel = Event()
    items = [dict(id=t['id'], after='New') for t in tracks]
    with pytest.raises(Cancelled):
        tag_replace.apply(store, items, 'title', cancel, lambda _: cancel.set())
    assert sum(t['tags']['title'] == 'New' for t in store.tracks()) == 1
    assert store.undo()
    assert all(t['tags']['title'] != 'New' for t in store.tracks())


def test_m4a_numbers_are_clean_after_successful_write(store, tmp_path, audio_factory):
    audio_factory(tmp_path / 'music' / 'a.m4a')
    scan(store, store.add_root(tmp_path / 'music'))
    track = store.tracks()[0]
    assert tag_writer.write(store, [(track, dict(tracknumber='1', discnumber='2'))], disk=True) == []
    assert store.track(track['id'])['dirty'] == 0
    assert metadata.read(track['path'])['tags']['tracknumber'] == '1/0'


def test_listening_clock_ignores_pauses_and_media_offsets(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(stats.time, 'monotonic', lambda: now[0])
    clock = stats.ListeningClock()
    clock.tick(True)
    now[0] = 4
    assert clock.tick(False) == 4
    now[0] = 100
    assert clock.tick(True) == 4
    now[0] = 103
    assert clock.tick() == 7


def test_player_statistics_use_elapsed_time_and_update_after_threshold(store, tmp_path, audio_factory, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from music_catalog_manager.ui.playback import PlaybackBar
    QApplication.instance() or QApplication([])
    _, _, tracks = collection(store, tmp_path, audio_factory)
    now = [0.0]
    monkeypatch.setattr(stats.time, 'monotonic', lambda: now[0])
    bar = PlaybackBar(store, lambda: [], lambda: [])
    class Player:
        def duration(self): return 300_000
    bar.player, bar.stats_track, bar.counted = Player(), tracks[0]['id'], False
    bar.listening.tick(True)
    bar.count_play(299_000)
    assert stats.summary(store)['plays'] == 0
    now[0] = 151
    bar.count_play(299_000)
    assert stats.summary(store)['plays'] == 1 and stats.summary(store)['seconds'] == 151
    bar.listening.tick(False)
    now[0] = 200
    bar.count_play(299_000)
    assert stats.summary(store)['seconds'] == 151
    bar.listening.tick(True)
    now[0] = 207
    bar.flush_statistics()
    assert stats.summary(store)['seconds'] == 158
    bar.player = None
    bar.close()


def test_rescan_removes_only_embedded_artwork(store, tmp_path, audio_factory):
    from music_catalog_manager.services.artwork import cache_image
    from mutagen.wave import WAVE
    from test_new_features import image
    root, rid, tracks = collection(store, tmp_path, audio_factory)
    metadata.write_safe(tracks[0]['path'], {}, image=image())
    scan(store, rid)
    manual = cache_image(store, tracks[1]['id'], image(), 'manual')
    audio = WAVE(tracks[0]['path'])
    audio.tags.delall('APIC')
    audio.save()
    # Force both tracks through a read, including the one with manual cached artwork.
    with store.connection() as db:
        db.execute('UPDATE tracks SET mtime=0')
    scan(store, rid)
    assert store.track(tracks[0]['id'])['artwork'] is None
    assert store.track(tracks[1]['id'])['artwork'] == manual.name
