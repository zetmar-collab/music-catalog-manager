"""Opt-in backups while the application is running, with scoped automatic-file retention."""
import re
import time
from datetime import datetime
from pathlib import Path
from music_catalog_manager.services import backup

PATTERN = re.compile(r'auto-catalog-\d{8}-\d{6}-\d{6}\.zip\Z')


def config(store):
    return dict(enabled=False, hours=24, directory=str((store.profile / 'scheduled-backups').resolve()),
                quota_mb=1024, keep=5) | store.setting('automatic_backup', {})


def configure(store, value):
    if value['hours'] not in (1, 6, 12, 24, 168) or not 1 <= value['keep'] <= 1000 or not 10 <= value['quota_mb'] <= 1_000_000:
        raise ValueError('Invalid automatic backup settings')
    if not Path(value['directory']).is_absolute():
        raise ValueError('Choose an absolute backup folder')
    store.set_setting('automatic_backup', value)


def due(store, now=None):
    settings = config(store)
    state = store.setting('automatic_backup_status', {})
    now = time.time() if now is None else now
    # Failed attempts wait five minutes instead of retrying on every timer tick.
    return settings['enabled'] and now - state.get('attempt', 0) >= 300 and now - state.get('success', 0) >= settings['hours'] * 3600


def run(store, cancel=None, progress=None):
    settings = config(store)
    folder = Path(settings['directory'])
    folder.mkdir(parents=True, exist_ok=True)
    state = store.setting('automatic_backup_status', {})
    state['attempt'] = time.time()
    store.set_setting('automatic_backup_status', state)
    try:
        quota = settings['quota_mb'] * 1024 * 1024
        estimate = store.path.stat().st_size + sum(p.stat().st_size for p in store.cache.glob('*.jpg'))
        if estimate > quota:
            raise ValueError('The catalog is larger than the automatic backup quota. Increase the limit.')
        destination = folder / f'auto-catalog-{datetime.now():%Y%m%d-%H%M%S-%f}.zip'
        backup.create(store, destination, cancel, progress, purpose='automatic_catalog')
        # Only validated, strictly named automatic copies in the configured directory are eligible.
        copies = []
        for path in folder.iterdir():
            if not PATTERN.fullmatch(path.name) or path.is_symlink() or not path.is_file():
                continue
            try:
                if backup.describe(path).get('purpose') == 'automatic_catalog':
                    copies.append(path)
            except (OSError, ValueError, KeyError, backup.zipfile.BadZipFile):
                continue
        copies.sort(key=lambda p: p.stat().st_mtime_ns, reverse=True)
        total = 0
        for index, path in enumerate(copies):
            backup.check_cancel(cancel)
            size = path.stat().st_size
            if path != destination and (index >= settings['keep'] or total + size > quota):
                backup.inspect(path, cancel)
                path.unlink()
            else:
                total += size
        state.update(success=time.time(), path=str(destination), error='')
        store.set_setting('automatic_backup_status', state)
        return dict(backup=str(destination), files=1)
    except Exception as exc:
        state['error'] = str(exc)
        store.set_setting('automatic_backup_status', state)
        raise
