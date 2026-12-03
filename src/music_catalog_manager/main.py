import argparse
import sys
from pathlib import Path


def main():
    from multiprocessing import freeze_support
    freeze_support()
    from music_catalog_manager.paths import default_profile
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', type=Path, default=default_profile())
    parser.add_argument('--smoke-test', action='store_true')
    parser.add_argument('--screenshot', type=Path)
    parser.add_argument('--verify-audio', type=Path)
    parser.add_argument('--verify-playback', type=Path)
    parser.add_argument('--verify-regex', action='store_true')
    args = parser.parse_args()
    if args.verify_regex:
        import json
        from music_catalog_manager.services import tag_replace
        rows = [dict(id=1, path='diagnostic', tags=dict(title='hello'))]
        matched = tag_replace.plan(rows, dict(field='title', find='h(.*)', replace=r'\1', regex=True))
        rows[0]['tags']['title'] = 'a' * 29 + '!'
        timed_out = False
        try:
            tag_replace.plan(rows, dict(field='title', find='(a+)+$', replace='x', regex=True))
        except ValueError as exc:
            timed_out = 'timed out' in str(exc)
        result = dict(passed=matched[0]['after'] == 'ello' and timed_out, timeout_verified=timed_out)
        args.profile.mkdir(parents=True, exist_ok=True)
        (args.profile / 'regex-result.json').write_text(json.dumps(result), encoding='utf-8')
        return 0 if result['passed'] else 1
    from PySide6.QtCore import QTimer, QLockFile
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QMessageBox
    from music_catalog_manager.database.store import SCHEMA_VERSION, Store
    from music_catalog_manager import __version__
    from music_catalog_manager.ui.window import MainWindow
    app = QApplication(sys.argv[:1])
    app.setApplicationName('Music Catalog Manager')
    app.setApplicationVersion(__version__)
    if sys.platform == 'win32':
        app.setFont(QFont('Segoe UI', 10))
    app.setDesktopFileName('music-catalog-manager')
    args.profile.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(args.profile / 'application.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.warning(None, 'Music Catalog Manager', 'Ten profil jest już otwarty. / This profile is already open.')
        return 1
    store = Store(args.profile)
    window = MainWindow(store)
    app.aboutToQuit.connect(window.shutdown)
    window.show()
    if args.verify_audio or args.verify_playback:
        def acceptance():
            import json
            import traceback
            from music_catalog_manager.diagnostics import verify_audio, verify_playback
            try:
                result = verify_playback(args.verify_playback) if args.verify_playback else verify_audio(args.verify_audio)
                result.setdefault('passed', True)
                code = 0 if result['passed'] else 1
            except Exception:
                result = {'passed': False, 'error': traceback.format_exc()}
                code = 1
            report_name = 'playback-result.json' if args.verify_playback else 'acceptance-result.json'
            (args.profile / report_name).write_text(json.dumps(result, indent=2), encoding='utf-8')
            app.exit(code)
        QTimer.singleShot(100, acceptance)
    if args.smoke_test:
        def smoke():
            import json
            from music_catalog_manager.ui.help_view import help_path
            if args.screenshot:
                args.screenshot.parent.mkdir(parents=True, exist_ok=True)
                if window.proxy.rowCount():
                    window.table.selectRow(0)
                window.grab().save(str(args.screenshot))
            build_info = Path(__file__).parent / 'resources' / 'build-info.json'
            (args.profile / 'smoke-result.json').write_text(json.dumps({'window_visible': window.isVisible(),
                'build': json.loads(build_info.read_text(encoding='utf-8')) if build_info.exists() else {},
                'smart_playlists': callable(getattr(window, 'smart_playlists_dialog', None)),
                'portable_collection': callable(getattr(window, 'create_portable_collection', None)),
                'version': __version__, 'playback_controls': hasattr(window, 'playback'),
                'add_folder_label': window.action_buttons[0].text(), 'schema': SCHEMA_VERSION, 'icon_loaded': not window.windowIcon().isNull(),
                'help_languages': [lang for lang in ('pl', 'en') if help_path(lang).is_file()],
                'playlist_grouping': window.group.count() == 5,
                'cover_search': hasattr(window, 'cover_online_button'),
                'catalog_cleanup': callable(getattr(window, 'clear_library_dialog', None)) and callable(getattr(window, 'remove_folder_dialog', None))}), encoding='utf-8')
            app.quit()
        QTimer.singleShot(1500, smoke)
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
