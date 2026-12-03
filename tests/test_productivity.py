import json
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QCheckBox, QPushButton

from music_catalog_manager.services import (automatic_backup, backup, device_export, organize_files,
    playlists, saved_views, task_history, tag_writer)
from music_catalog_manager.services.library import Library
from music_catalog_manager.services.scanner import scan
from music_catalog_manager.ui.window import MainWindow


def wait(predicate):
    deadline = time.monotonic() + 8
    while not predicate() and time.monotonic() < deadline:
        QTest.qWait(10)
    assert predicate()


def tracks(store, tmp_path, audio_factory):
    for name in ('a.wav', 'b.wav'):
        audio_factory(tmp_path / 'music' / name)
    scan(store, store.add_root(tmp_path / 'music'))
    return sorted(store.tracks(), key=lambda row: row['path'])


def test_append_preserves_order_repeats_and_undo_guards_later_changes(store, tmp_path, audio_factory):
    a, b = tracks(store, tmp_path, audio_factory)
    pid = playlists.save(store, 'List', [a['id']])
    assert playlists.append(store, pid, [a['id'], b['id'], b['id']], unique=True) == 1
    assert [t['id'] for t in playlists.tracks(store, pid)] == [a['id'], b['id']]
    assert playlists.undo_append(store)
    assert [t['id'] for t in playlists.tracks(store, pid)] == [a['id']]
    assert playlists.append(store, pid, [b['id'], b['id']]) == 2
    playlists.save(store, 'List', [], pid)
    with pytest.raises(ValueError, match='changed'):
        playlists.undo_append(store)
    assert playlists.tracks(store, pid) == []


def test_saved_views_persist_and_reject_invalid_sort(store):
    view = dict(options=dict(query='artist:Queen', sort='title', filters={'format': 'FLAC'}, descending=True), group=0)
    saved_views.save(store, 'Rock', view)
    view['options']['query'] = 'changed'
    assert saved_views.lists(store)['Rock']['options']['query'] == 'artist:Queen'
    with pytest.raises(ValueError):
        saved_views.save(store, 'Bad', dict(options=dict(sort='drop table')))
    saved_views.remove(store, 'Rock')
    assert saved_views.lists(store) == {}


def test_conflict_review_preserves_existing_files_and_playlist_repeats(store, tmp_path, audio_factory):
    a, b = tracks(store, tmp_path, audio_factory)
    target = tmp_path / 'device'
    original = device_export.plan([a, b, a], target)
    collision = target / original['files'][0]['relative']
    collision.parent.mkdir(parents=True)
    collision.write_bytes(b'keep')
    conflicts = device_export.conflicts(original)
    assert len(conflicts) == 1
    renamed = device_export.resolve(original, {str(conflicts[0]['id']): 'rename'})
    assert renamed['files'][0]['relative'] == renamed['files'][2]['relative']
    result = device_export.execute(renamed)
    assert result['copied'] == 2 and collision.read_bytes() == b'keep'
    skipped = device_export.resolve(original, {str(conflicts[0]['id']): 'skip'})
    assert len(skipped['files']) == 1
    music = tmp_path / 'music'
    collision = music / 'out' / 'a.wav'
    collision.parent.mkdir()
    collision.write_bytes(b'keep')
    report = organize_files.preview([a, b], 'out/{title}', music, store.roots(), 'report')
    assert len(report['conflicts']) == 1
    resolved = organize_files.preview([a, b], 'out/{title}', music, store.roots(), {str(a['id']): 'rename'})
    organize_files.execute(store, resolved)
    assert collision.read_bytes() == b'keep'
    assert all(Path(t['path']).is_file() for t in store.tracks())


def test_automatic_backup_schedule_retention_and_failure_status(store, tmp_path, monkeypatch):
    folder = tmp_path / 'scheduled'
    automatic_backup.configure(store, dict(enabled=True, hours=1, directory=str(folder), quota_mb=10, keep=1))
    assert automatic_backup.due(store)
    first = automatic_backup.run(store)['backup']
    assert not automatic_backup.due(store)
    manual = folder / 'manual.zip'
    backup.create(store, manual)
    disguised_manual = folder / 'auto-catalog-20000101-000000-000000.zip'
    backup.create(store, disguised_manual)
    second = automatic_backup.run(store)['backup']
    assert not Path(first).exists() and Path(second).exists() and manual.exists() and disguised_manual.exists()
    safety = folder / 'before-keep.zip'
    backup.create(store, safety)
    monkeypatch.setattr(backup, 'create', lambda *args, **kwargs: (_ for _ in ()).throw(OSError('full disk')))
    with pytest.raises(OSError):
        automatic_backup.run(store)
    state = store.setting('automatic_backup_status')
    assert 'full disk' in state['error'] and state['path'] == second and safety.exists()
    assert not automatic_backup.due(store, state['attempt'] + 1)


def test_task_history_records_partial_writes_and_safe_retry_payload(store, tmp_path, audio_factory):
    rows = tracks(store, tmp_path, audio_factory)
    task = task_history.begin(store, 'Write tags')
    Path(rows[1]['path']).unlink()
    result = tag_writer.report(store, [(t, {'title': 'Changed'}) for t in rows], disk=True)
    task_history.finish(store, task, result)
    entry = task_history.rows(store)[0]
    assert entry['status'] == 'partial' and entry['successful'] == 1 and entry['failed'] == 1
    assert entry['retry'][0]['id'] == rows[1]['id'] and entry['retry'][0]['changes']['title'] == 'Changed'
    assert json.dumps(entry)


def test_library_iterator_does_not_repeat_count_query(store, monkeypatch):
    statements = []
    original = store.connection
    from contextlib import contextmanager
    @contextmanager
    def traced():
        with original() as db:
            db.set_trace_callback(statements.append)
            yield db
    monkeypatch.setattr(store, 'connection', traced)
    assert list(Library(store).all()) == []
    assert not any('SELECT count(*) FROM tracks t' in sql for sql in statements)


def test_editor_accessibility_validation_and_named_view_application(store, tmp_path, audio_factory, monkeypatch):
    app = QApplication.instance() or QApplication([])
    rows = tracks(store, tmp_path, audio_factory)
    store.set_setting('language', 'en')
    store.set_setting('media_keys', False)
    window = MainWindow(store)
    window.show()
    wait(lambda: not window.loading_library)
    window.table.selectRow(0)
    checked = []
    def edit():
        dialog = app.activeModalWidget()
        fields = dialog.findChildren(QLineEdit)
        assert len(fields) == 10
        assert all(QAccessible.queryAccessibleInterface(f).text(QAccessible.Text.Name) for f in fields)
        number = next(f for f in fields if f.accessibleName() == 'Track number')
        number.setText('bad')
        next(c for c in dialog.findChildren(QCheckBox) if c.text() == 'Track number').setChecked(True)
        next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Save in catalog').click()
        checked.append(dialog.isVisible())
        dialog.reject()
    QTimer.singleShot(100, edit)
    window.edit_tags()
    assert checked == [True]
    saved_views.save(store, 'WAV', dict(options=dict(query='format:wav', filters={}, sort='path', descending=True), group=0))
    def apply():
        dialog = app.activeModalWidget()
        next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Apply').click()
    QTimer.singleShot(100, apply)
    window.saved_views_dialog()
    wait(lambda: not window.loading_library and window.search.text() == 'format:wav')
    assert window.query_sort == 'path' and window.query_descending
    assert window.model.rowCount() == 2
    assert len(window.tools_menu.actions()) < 15
    assert any(a.data() == 'Tasks and reports' for a in window.command_actions)
    window.close()


def test_productivity_dialogs_construct_and_scheduler_is_opt_in(store, monkeypatch):
    QApplication.instance() or QApplication([])
    store.set_setting('media_keys', False)
    window = MainWindow(store)
    wait(lambda: not window.loading_library)
    titles = []
    monkeypatch.setattr(QDialog, 'exec', lambda d: (titles.append(d.windowTitle()), QDialog.Rejected)[1])
    window.automatic_backup_settings()
    window.task_history_dialog()
    window.command_palette()
    window.check_automatic_backup()
    assert window.worker is None
    assert len(titles) == 3
    window.close()
