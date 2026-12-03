"""Collection workflows built on existing services and explicit review before mutation."""
from datetime import datetime

from PySide6.QtWidgets import (QVBoxLayout, QFormLayout, QDialogButtonBox, QLineEdit,
    QComboBox, QCheckBox, QInputDialog, QMessageBox, QLabel, QPushButton, QListWidget,
    QFileDialog, QSpinBox)

from music_catalog_manager.ui.dialogs import QDialog
from music_catalog_manager.ui.models import tr
from music_catalog_manager.services import playlists, saved_views, automatic_backup, task_history


class ProductivityViews:
    def append_to_playlist(self):
        selected = self.selected()
        lists = playlists.lists(self.store)
        if not selected or not lists:
            QMessageBox.information(self, tr('Add to playlist'), tr('Select tracks and create a playlist first.'))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr('Add to playlist'))
        form = QFormLayout(dialog)
        choice = QComboBox()
        for item in lists:
            choice.addItem(item['name'], item['id'])
        unique = QCheckBox(tr('Skip tracks already in the playlist'))
        form.addRow(tr('Playlist'), choice)
        form.addRow(unique)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() == QDialog.Accepted:
            pid, skip = choice.currentData(), unique.isChecked()
            self.start(lambda cancel, progress: playlists.append(self.store, pid, [t['id'] for t in selected], skip),
                       lambda count: self.status.setText(tr('Added to playlist:') + ' ' + str(count)), task_name='Add to playlist')

    def undo_playlist_append(self):
        if self.store.setting('playlist_append_undo') and self.confirm(tr('Undo the last addition to a playlist?')):
            self.start(lambda cancel, progress: playlists.undo_append(self.store), task_name='Undo playlist addition')

    def save_named_view(self):
        name, ok = QInputDialog.getText(self, tr('Save library view'), tr('Name'))
        if not ok or not name.strip():
            return
        if name.strip() in saved_views.lists(self.store) and not self.confirm(tr('Replace the saved view?')):
            return
        view = dict(options=self.library_options(), group=self.group.currentIndex(), group_value=self.groups.currentData(),
                    header=bytes(self.table.horizontalHeader().saveState()).hex())
        saved_views.save(self.store, name, view)
        self.status.setText(tr('View saved.'))

    def saved_views_dialog(self):
        views = saved_views.lists(self.store)
        names = sorted(views)
        def apply(index, dialog):
            if index < 0:
                return
            from PySide6.QtCore import QByteArray
            view = saved_views.validate(self.store, views[names[index]])
            self.clear_filters()
            options = view['options']
            self.query_sort = options.get('sort', 'title')
            self.query_descending = options.get('descending', False)
            if view.get('header'):
                self.table.horizontalHeader().restoreState(QByteArray.fromHex(view['header'].encode()))
            for i, action in enumerate(self.column_actions):
                action.setChecked(not self.table.isColumnHidden(i))
            self.pending_view = view
            self.refresh()
            dialog.accept()
        def remove(index, dialog):
            if index >= 0 and self.confirm(tr('Delete saved view?') + '\n' + names[index]):
                saved_views.remove(self.store, names[index])
                dialog.accept()
        dialog, _ = self.table_dialog('Saved library views', ['Name', 'Search'],
            [(n, views[n]['options'].get('query', '')) for n in names], [('Apply', apply), ('Delete', remove)])
        dialog.exec()

    def review_conflicts(self, rows):
        if not rows:
            return {}
        dialog, table = self.table_dialog('Resolve file conflicts', ['Source', 'Existing destination', 'Action'],
            [(r['source'], r['destination'], '') for r in rows])
        choices = []
        for index in range(len(rows)):
            combo = QComboBox()
            combo.addItem(tr('Skip this file'), 'skip')
            combo.addItem(tr('Use a new numbered name'), 'rename')
            combo.setAccessibleName(tr('Action') + f' {index + 1}')
            table.setCellWidget(index, 2, combo)
            choices.append(combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Apply).clicked.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        dialog.layout().addWidget(buttons)
        if dialog.exec() != QDialog.Accepted:
            return None
        return {str(row['id']): choice.currentData() for row, choice in zip(rows, choices)}

    def automatic_backup_settings(self):
        settings = automatic_backup.config(self.store)
        state = self.store.setting('automatic_backup_status', {})
        dialog = QDialog(self)
        dialog.setWindowTitle(tr('Automatic catalog backups'))
        form = QFormLayout(dialog)
        enabled = QCheckBox(tr('Back up the catalog while this application is running'))
        enabled.setChecked(settings['enabled'])
        form.addRow(enabled)
        interval = QComboBox()
        for hours in (1, 6, 12, 24, 168):
            interval.addItem(f'{hours} h', hours)
        interval.setCurrentIndex(max(0, interval.findData(settings['hours'])))
        form.addRow(tr('Interval'), interval)
        directory = QLineEdit(settings['directory'])
        form.addRow(tr('Backup folder'), directory)
        browse = QPushButton(tr('Choose folder'))
        def choose():
            path = QFileDialog.getExistingDirectory(self, tr('Backup folder'), directory.text())
            if path:
                directory.setText(path)
        browse.clicked.connect(choose)
        form.addRow(browse)
        keep, quota = QSpinBox(), QSpinBox()
        keep.setRange(1, 1000)
        keep.setValue(settings['keep'])
        quota.setRange(10, 1_000_000)
        quota.setSuffix(' MiB')
        quota.setValue(settings['quota_mb'])
        form.addRow(tr('Keep newest automatic backups'), keep)
        form.addRow(tr('Maximum space for automatic backups'), quota)
        note = QLabel(tr('Catalog and artwork only; audio is not included. Older automatic copies in this folder are removed to meet these limits. Manual and safety backups are preserved.'))
        note.setWordWrap(True)
        form.addRow(note)
        last = datetime.fromtimestamp(state['success']).strftime('%Y-%m-%d %H:%M') if state.get('success') else tr('Never')
        form.addRow(tr('Last successful backup'), QLabel(last))
        if state.get('error'):
            error = QLabel(tr('Last attempt failed:') + ' ' + state['error'])
            error.setWordWrap(True)
            form.addRow(error)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        def save():
            try:
                automatic_backup.configure(self.store, dict(enabled=enabled.isChecked(), hours=interval.currentData(),
                    directory=directory.text().strip(), keep=keep.value(), quota_mb=quota.value()))
            except ValueError as exc:
                self.error(exc)
                return
            dialog.accept()
        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        dialog.exec()

    def check_automatic_backup(self):
        if not self.closing and not self.worker and not self.loading_library and automatic_backup.due(self.store):
            self.start(lambda cancel, progress: automatic_backup.run(self.store, cancel, progress),
                       task_name='Automatic catalog backup')

    def command_palette(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr('Find a command'))
        dialog.resize(680, 480)
        layout = QVBoxLayout(dialog)
        search = QLineEdit()
        search.setPlaceholderText(tr('Type a command, for example playlist or backup'))
        search.setAccessibleName(tr('Find a command'))
        layout.addWidget(search)
        view = QListWidget()
        view.setAccessibleName(tr('Commands'))
        layout.addWidget(view)
        matching = []
        synonyms = {'backup': 'kopia kopie backup przywracanie', 'playlist': 'playlista lista playlist',
                    'tag': 'tag metadane opis', 'play': 'odtwórz odtwarzanie play', 'folder': 'folder katalog pliki'}
        def update():
            matching.clear()
            view.clear()
            for command in self.command_actions:
                haystack = command.text().casefold() + ' ' + command.data().casefold()
                for key, words in synonyms.items():
                    if key in command.data().casefold():
                        haystack += ' ' + words
                if all(word in haystack for word in search.text().casefold().split()):
                    matching.append(command)
                    view.addItem(command.text() + ('' if command.isEnabled() else ' — ' + tr('Select tracks first')))
            if view.count():
                view.setCurrentRow(0)
        def run():
            index = view.currentRow()
            if index >= 0 and matching[index].isEnabled() and not self.worker:
                command = matching[index]
                dialog.accept()
                command.trigger()
        search.textChanged.connect(update)
        search.returnPressed.connect(run)
        view.itemActivated.connect(lambda _: run())
        update()
        search.setFocus()
        dialog.exec()

    def task_history_dialog(self):
        entries = list(reversed(task_history.rows(self.store)))
        def details(index, dialog):
            if index >= 0:
                entry = entries[index]
                self.preview('Task details', tr('Status') + ': ' + tr(entry['status']) + '\n' +
                             '\n'.join(entry.get('errors', [])) + '\n\n' + tr('Processed') + ': ' + str(entry.get('progress', {})))
        def retry(index, dialog):
            if index < 0 or not entries[index].get('retry'):
                return
            payload = entries[index]['retry']
            if self.preview('Retry failed files', '\n'.join(p['path'] for p in payload)):
                dialog.accept()
                self.retry_failed_tags(payload)
        dialog, table = self.table_dialog('Tasks and reports', ['Started', 'Task', 'Status', 'Successful', 'Failed'],
            [(e['started'], tr(e['name']), tr('interrupted' if e['status'] == 'running' and not self.worker else e['status']),
              e['successful'], e['failed']) for e in entries], [('Details', details), ('Retry failed files', retry)])
        only_problems = QCheckBox(tr('Only problems'))
        only_problems.toggled.connect(lambda checked: [table.setRowHidden(i, checked and e['status'] in ('success', 'running')) for i, e in enumerate(entries)])
        dialog.layout().insertWidget(0, only_problems)
        note = QLabel(tr('Retry is available for tag writes without images. Other operations must be previewed again. Interrupted file moves are never replayed automatically.'))
        note.setWordWrap(True)
        dialog.layout().insertWidget(0, note)
        dialog.exec()

    def retry_failed_tags(self, payload):
        from music_catalog_manager.services import tag_writer
        def work(cancel, progress):
            reports = []
            for item in payload:
                if cancel.is_set():
                    break
                try:
                    track = self.store.track(item['id'])
                    if track['path'] != item['path'] or track['file_key'] != item.get('file_key'):
                        raise ValueError(tr('File identity changed. Preview the operation again.'))
                    reports.append(tag_writer.report(self.store, [(track, item['changes'])], item['disk'], item['copies'],
                        update_catalog=item['update_catalog'], cancel=cancel))
                except (KeyError, ValueError) as exc:
                    reports.append(dict(successful=0, failed=1, errors=[str(exc)], retry=[]))
                progress(dict(processed=len(reports), total=len(payload)))
            return dict(successful=sum(r['successful'] for r in reports), failed=sum(r['failed'] for r in reports),
                        errors=[e for r in reports for e in r['errors']], retry=[p for r in reports for p in r['retry']])
        self.start(work, self.tag_write_summary, lock_playback=any(p['disk'] for p in payload), task_name='Retry failed files')

    def tag_write_summary(self, result):
        message = tr('Saved tracks:') + ' ' + str(result['successful']) + '\n' + tr('Failed:') + ' ' + str(result['failed'])
        self.status.setText(message.replace('\n', ' · '))
        if result['errors']:
            self.error(message + '\n' + '\n'.join(result['errors']))

    def repair_collection_dialog(self):
        from music_catalog_manager.services import organize
        def show(issues):
            labels = {'missing_tags': 'Missing tags', 'missing_artwork': 'Without artwork', 'unavailable': 'Unavailable',
                      'artist_variants': 'Artist spelling variants', 'album_numbering': 'Album numbering', 'invalid_track_total': 'Invalid track total'}
            def repair(index, dialog):
                if index < 0:
                    return
                issue = issues[index]
                dialog.accept()
                if issue['kind'] == 'artist_variants':
                    self.clear_filters()
                    self.find_replace_dialog(dict(field='artist', find=issue['values'][-1], replace=issue['values'][0], whole=True))
                    return
                if issue['kind'] == 'unavailable':
                    self.folders_dialog()
                    return
                def ready(rows):
                    self.repair_tracks = rows
                    self.repair_tracks_dialog(issue)
                self.start(lambda cancel, progress: [t for t in self.library.all(cancel=cancel)
                    if (issue.get('path') == t['path'] if issue.get('path') else
                        bool(issue.get('album')) and organize.normalized_name(t['tags'].get('albumartist') or t['tags'].get('artist', '')) == issue['album'][0]
                        and organize.normalized_name(t['tags'].get('album', '')) == issue['album'][1]
                        and (t['tags'].get('discnumber', '').split('/')[0] or '1') == issue['album'][2])], ready, task_name='Repair collection')
            dialog, _ = self.table_dialog('Repair collection', ['Issue', 'File / Album'],
                [(tr(labels[i['kind']]), i.get('path') or ' · '.join(i.get('album', i.get('values', [])))) for i in issues], [('Review and repair', repair)])
            if not issues:
                dialog.layout().insertWidget(0, QLabel(tr('No problems found.')))
            dialog.exec()
        self.start(lambda cancel, progress: organize.quality(self.library.all(cancel=cancel), cancel), show, task_name='Repair collection')

    def repair_tracks_dialog(self, issue):
        tracks = self.repair_tracks
        def edit(index, dialog):
            if index >= 0:
                dialog.accept()
                self.edit_tags(tracks=[tracks[index]])
        def cover(index, dialog):
            if index >= 0:
                dialog.accept()
                self.choose_local_cover([tracks[index]])
        dialog, _ = self.table_dialog('Review affected tracks', ['Title', 'Artist', 'Disc number', 'Track number', 'File'],
            [(t['tags'].get('title'), t['tags'].get('artist'), t['tags'].get('discnumber'), t['tags'].get('tracknumber'), t['path']) for t in tracks],
            [('Edit tags', edit), ('Choose local image', cover)])
        dialog.exec()
