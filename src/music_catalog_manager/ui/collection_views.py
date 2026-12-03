"""Dialogs for profile repair, tag differences, search and replace, statistics, device export and file organization."""
from music_catalog_manager.ui.dialogs import QDialog
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from music_catalog_manager.ui.models import LABELS, tr


def label(field):
    return tr(LABELS.get(field, field))


class CollectionViews:
    # Feature 1: check and repair the profile.
    def profile_check_dialog(self):
        from music_catalog_manager.services import profile_check
        def checked(report):
            counts = [('Missing cached artwork', len(report['missing_artwork'])),
                      ('Unused cached images', len(report['orphan_cache'])),
                      ('Missing original audio copies', len(report['missing_audio_backups'])),
                      ('Stale temporary folders', len(report['stale_temporary']))]
            if not any(count for _, count in counts):
                QMessageBox.information(self, tr('Check and repair profile'), tr('No problems found.'))
                return
            lines = [tr(name) + ': ' + str(count) for name, count in counts]
            lines += ['', tr('Missing artwork is recovered from embedded images when possible; other references are removed.'),
                      tr('Unused cached images, records of missing audio copies and stale temporary folders are deleted.'),
                      tr('Audio files and backup archives are never changed. A catalog backup is created first.')]
            if self.preview('Check and repair profile', '\n'.join(lines)):
                self.start(lambda cancel, progress: profile_check.repair(self.store, report, cancel, progress), repaired)
        def repaired(result):
            QMessageBox.information(self, tr('Check and repair profile'), '\n'.join([
                tr('Recovered artwork') + ': ' + str(result['recovered_artwork']),
                tr('Removed artwork references') + ': ' + str(result['removed_references']),
                tr('Removed cached images') + ': ' + str(result['removed_cache']),
                tr('Removed backup records') + ': ' + str(result['removed_backup_records']),
                tr('Removed temporary folders') + ': ' + str(result['removed_temporary']),
                tr('Safety backup:') + ' ' + result['backup']]))
        self.start(lambda cancel, progress: profile_check.check(self.store, cancel), checked)

    # Feature 2: compare catalog and file tags field by field.
    def tag_diff_dialog(self):
        from music_catalog_manager.services import tag_diff
        selected = self.selected()
        options = self.library_options()
        def work(cancel, progress):
            tracks = selected or list(self.library.all(cancel=cancel, **dict(options, quick='pending')))
            return tag_diff.differences(tracks, cancel, progress), {t['id']: t for t in tracks}
        def show(result):
            (rows, errors), tracks = result
            if not rows:
                QMessageBox.information(self, tr('Compare catalog and files'), tr('Catalog and files match.') +
                    ('\n\n' + '\n'.join(e['path'] + ': ' + e['error'] for e in errors) if errors else ''))
                return
            table = None
            def chosen():
                return [rows[i] for i in range(len(rows)) if table.item(i, 0).checkState() == Qt.Checked]
            def to_files(index, dialog):
                picked = [r for r in chosen()]
                from music_catalog_manager.services import metadata
                if not picked:
                    return
                if not all(metadata.writable(tracks[r['id']]['path']) and tracks[r['id']]['available'] for r in picked):
                    raise ValueError(tr('Read-only format'))
                items = [(tracks[tid], changes) for tid, changes in tag_diff.group(picked, 'catalog').items()]
                dialog.accept()
                self.write_items(items, disk=True, copies=True, update_catalog=False)
            def to_catalog(index, dialog):
                picked = chosen()
                if picked and self.confirm(tr('Replace catalog values with the values stored in files?')):
                    dialog.accept()
                    self.start(lambda cancel, progress: tag_diff.revert(self.store, picked))
            dialog, table = self.table_dialog('Compare catalog and files', ['Apply', 'File', 'Field', 'Catalog', 'In file'],
                [('', Path(r['path']).name, label(r['field']), r['catalog'], r['file']) for r in rows],
                [('Write selected to files', to_files), ('Use file values in catalog', to_catalog)])
            for i in range(len(rows)):
                item = table.item(i, 0)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked)
            dialog.exec()
        self.start(work, show)

    # Feature 3: find and replace in tags.
    def find_replace_dialog(self, preset=None):
        from PySide6.QtWidgets import QCheckBox, QComboBox, QDialogButtonBox, QFormLayout, QLineEdit
        from music_catalog_manager.services import tag_replace
        dialog = QDialog(self)
        dialog.setWindowTitle(tr('Find and replace in tags'))
        form = QFormLayout(dialog)
        field = QComboBox()
        for key in tag_replace.FIELDS:
            field.addItem(label(key), key)
        field.setCurrentIndex(max(0, field.findData((preset or {}).get('field', 'artist'))))
        find, replace = QLineEdit((preset or {}).get('find', '')), QLineEdit((preset or {}).get('replace', ''))
        regex, case = QCheckBox(tr('Regular expression')), QCheckBox(tr('Match case'))
        whole = QCheckBox(tr('Whole value only'))
        whole.setChecked(bool((preset or {}).get('whole')))
        scope = QComboBox()
        scope.addItem(tr('Selected tracks'), 'selected')
        scope.addItem(tr('All tracks in the current view'), 'view')
        scope.setCurrentIndex(1 if preset or not self.selected() else 0)
        for text, widget in [('Field', field), ('Find', find), ('Replace with', replace), ('', regex), ('', case), ('', whole), ('Scope', scope)]:
            form.addRow(tr(text) if text else '', widget)
        buttons = QDialogButtonBox()
        buttons.addButton(tr('Preview'), QDialogButtonBox.AcceptRole)
        buttons.addButton(tr('Cancel'), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.Accepted or not find.text():
            return
        rule = dict(field=field.currentData(), find=find.text(), replace=replace.text(), regex=regex.isChecked(),
                    case=case.isChecked(), whole=whole.isChecked())
        tag_replace.compile_rule(rule)
        selected = self.selected() if scope.currentData() == 'selected' else None
        options = self.library_options()
        def work(cancel, progress):
            tracks = selected if selected is not None else self.library.all(cancel=cancel, **options)
            return tag_replace.plan(tracks, rule, cancel)
        def preview(plan):
            if not plan:
                QMessageBox.information(self, tr('Find and replace in tags'), tr('No matching values.'))
                return
            shown = plan[:500]
            text = tr('Destination: database only') + '\n' + tr('Tracks') + f': {len(plan)}\n\n' + '\n'.join(
                f"{p['path']}\n{label(rule['field'])}: {p['before']} → {p['after']}" for p in shown)
            if len(plan) > len(shown):
                text += '\n…'
            if self.preview('Preview changes', text):
                self.start(lambda cancel, progress: tag_replace.apply(self.store, plan, rule['field'], cancel, progress))
        self.start(work, preview)

    def save_search_as_smart_playlist(self):
        from PySide6.QtWidgets import QInputDialog
        from music_catalog_manager.services import search_query, smart_playlists
        definition = search_query.to_smart_playlist(self.search.text())
        name, ok = QInputDialog.getText(self, tr('Save search as smart playlist'), tr('Name'), text=self.search.text()[:200])
        if ok and name.strip():
            smart_playlists.save(self.store, name, definition['mode'], definition['rules'])
            self.status.setText(tr('Playlist saved.'))
            self.refresh()

    # Feature 4: favorites and listening statistics.
    def toggle_favorite(self):
        from music_catalog_manager.services import stats
        tracks = self.selected()
        if tracks:
            stats.set_favorite(self.store, [t['id'] for t in tracks], not all(t.get('favorite') for t in tracks))
            self.refresh()

    def statistics_dialog(self):
        from music_catalog_manager.services import stats
        def show(summary):
            rows = [(tr('Plays'), summary['plays'], ''), (tr('Listening time'), stats.duration_text(summary['seconds']), ''),
                    (tr('Favorites'), summary['favorites'], ''), ('', '', '')]
            rows += [(tr('Most played'), f"{r['plays']}×", f"{r['artist']} — {r['title']}") for r in summary['top_tracks']]
            rows += [(tr('Top artist'), f"{r['plays']}×", r['artist']) for r in summary['top_artists']]
            rows += [(tr('Recently played'), r['played'], f"{r['artist']} — {r['title']}") for r in summary['recent']]
            dialog, _ = self.table_dialog('Listening statistics', ['Item', 'Value', 'Details'], rows)
            dialog.exec()
        self.start(lambda cancel, progress: stats.summary(self.store), show)

    # Feature 6: copy a playlist or the selection to a device folder.
    def export_to_device(self, tracks=None, name=None):
        from PySide6.QtWidgets import QFileDialog, QInputDialog
        from music_catalog_manager.services import device_export
        if tracks is None:
            tracks = self.selected()
        if not tracks:
            QMessageBox.information(self, tr('Copy to device'), tr('Select tracks or choose a playlist.'))
            return
        target = QFileDialog.getExistingDirectory(self, tr('Copy to device'))
        if not target:
            return
        layouts = [tr('Artist / Album folders'), tr('One folder')]
        layout, ok = QInputDialog.getItem(self, tr('Copy to device'), tr('Folder layout'), layouts, 0, False)
        if not ok:
            return
        playlist_name = name or 'Music Catalog'
        def prepared(result):
            plan, collisions = result
            choices = self.review_conflicts(collisions)
            if choices is None:
                return
            plan = device_export.resolve(plan, choices)
            text = (tr('Files') + f": {len(plan['files'])}\n" + tr('Required disk space:') + f" {plan['bytes']:,} B\n" +
                    tr('Missing source files') + f": {len(plan['missing'])}\n" + tr('Playlist') + f": {plan['playlist']}\n\n" +
                    tr('Existing files are never overwritten; identical files are skipped.') + '\n' +
                    '\n'.join(f['relative'] for f in plan['files'][:300]))
            if self.preview('Copy to device', text):
                self.start(lambda cancel, progress: device_export.execute(plan, cancel, progress),
                    lambda result: QMessageBox.information(self, tr('Copy to device'),
                        tr('Copied') + f": {result['copied']}\n" + tr('Skipped') + f": {result['skipped']}\n" + result['playlist']), task_name='Copy to device')
        def prepare(cancel, progress):
            plan = device_export.plan(tracks, target, 'album' if layout == layouts[0] else 'flat', playlist_name)
            return plan, device_export.conflicts(plan, cancel)
        self.start(prepare, prepared, task_name='Preview device export')

    def export_playlist_to_device(self, pid, name):
        from music_catalog_manager.services import playlists
        self.start(lambda cancel, progress: playlists.tracks(self.store, pid, cancel), lambda rows: self.export_to_device(rows, name))

    # Feature 8: move files into a folder template.
    def organize_files_dialog(self):
        from PySide6.QtWidgets import QFileDialog, QInputDialog
        from music_catalog_manager.services import organize_files
        tracks = self.selected()
        if not tracks:
            return
        template, ok = QInputDialog.getText(self, tr('Organize files into folders'),
            tr('Folder and file template (relative to the target folder)'), text=organize_files.DEFAULT_TEMPLATE)
        if not ok or not template.strip():
            return
        target = QFileDialog.getExistingDirectory(self, tr('Target folder'), str(Path(tracks[0]['path']).parent.parent))
        if not target:
            return
        roots = self.store.roots()
        def show(plan):
            lines = [f'{source}\n→ {destination}' for _, source, destination in plan['moves'][:300]]
            text = (tr('Files to move') + f": {len(plan['moves'])}\n" + tr('Unchanged') + f": {plan['unchanged']}\n" +
                    tr('folder.jpg is moved along when every audio file of its folder moves.') + '\n' +
                    tr('Use Tools → Undo file organization to move the files back.') + '\n\n' + '\n'.join(lines))
            if plan['moves'] and self.preview('Organize files into folders', text):
                self.start(lambda cancel, progress: organize_files.execute(self.store, plan, cancel, progress),
                           lock_playback=True, task_name='Organize files into folders')
            elif not plan['moves']:
                QMessageBox.information(self, tr('Organize files into folders'), tr('No files to move.'))
        def reviewed(plan):
            choices = self.review_conflicts(plan['conflicts'])
            if choices is not None:
                self.start(lambda cancel, progress: organize_files.preview(tracks, template, target, roots, choices),
                           show, task_name='Preview file organization')
        self.start(lambda cancel, progress: organize_files.preview(tracks, template, target, roots, 'report'),
                   reviewed, task_name='Preview file organization')

    def undo_organize(self):
        from music_catalog_manager.services import organize_files
        operation = organize_files.last_operation(self.store)
        if not operation:
            QMessageBox.information(self, tr('Undo file organization'), tr('No file organization to undo.'))
            return
        if self.confirm(tr('Move files back to their previous locations?') + f"\n{tr('Files')}: {len(operation['moves'])}"):
            def done(count):
                message = tr('Restored files:') + ' ' + str(count)
                if organize_files.last_operation(self.store):
                    message += '\n' + tr('Some conflicts remain. Resolve them and run Undo file organization again.')
                QMessageBox.information(self, tr('Undo file organization'), message)
            self.start(lambda cancel, progress: organize_files.undo(self.store, operation, cancel, progress),
                       done, lock_playback=True, task_name='Undo file organization')
