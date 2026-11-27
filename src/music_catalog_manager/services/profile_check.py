"""Profile consistency check and confirmed repair. Never touches audio files or backup archives."""
import shutil
import time
from datetime import datetime
from pathlib import Path

from music_catalog_manager.services import backup, metadata
from music_catalog_manager.services.artwork import cache_image

STALE_SECONDS = 24 * 3600


def check(store, cancel=None):
    """Report problems that block or slow catalog operations."""
    with store.connection() as db:
        artwork = [dict(r) for r in db.execute('SELECT a.track_id,a.path,t.path AS audio FROM artwork a JOIN tracks t ON t.id=a.track_id')]
        copies = [dict(r) for r in db.execute('SELECT id,backup_path FROM audio_backups')]
    referenced = {row['path'] for row in artwork}
    missing_artwork = []
    for row in artwork:
        backup.check_cancel(cancel)
        if not (store.cache / row['path']).is_file():
            missing_artwork.append(row)
    orphan_cache = []
    for path in store.cache.glob('*.jpg'):
        backup.check_cancel(cancel)
        if path.name not in referenced:
            orphan_cache.append(dict(path=str(path), bytes=path.stat().st_size))
    missing_copies = [row for row in copies if not Path(row['backup_path']).is_file()]
    now = time.time()
    stale = [str(p) for p in store.profile.iterdir()
             if p.is_dir() and p.name.startswith(('tmp', '.mcm-')) and now - p.stat().st_mtime > STALE_SECONDS]
    return dict(missing_artwork=missing_artwork, orphan_cache=orphan_cache,
                missing_audio_backups=missing_copies, stale_temporary=stale)


def repair(store, report, cancel=None, progress=None):
    """Apply a reviewed report after a safety backup; returns counts of what changed."""
    safety = store.profile / f'before-repair-{datetime.now():%Y%m%d-%H%M%S-%f}.zip'
    backup.create(store, safety, cancel)
    result: dict[str, int] = dict(recovered_artwork=0, removed_references=0, removed_cache=0,
                                  removed_backup_records=0, removed_temporary=0)
    for index, row in enumerate(report['missing_artwork']):
        backup.check_cancel(cancel)
        image = None
        try:
            image = metadata.read(row['audio'])['image']
        except Exception:
            image = None
        if image:
            try:
                cache_image(store, row['track_id'], image, 'embedded')
                result['recovered_artwork'] += 1
                continue
            except Exception:
                pass
        with store.connection() as db:
            db.execute('DELETE FROM artwork WHERE track_id=? AND path=?', (row['track_id'], row['path']))
        result['removed_references'] += 1
        if progress:
            progress(dict(artwork=index + 1, total=len(report['missing_artwork'])))
    with store.connection() as db:
        referenced = {r[0] for r in db.execute('SELECT DISTINCT path FROM artwork')}
    for item in report['orphan_cache']:
        backup.check_cancel(cancel)
        path = Path(item['path'])
        # Re-check: a repair or another operation may have started using the image.
        if path.parent == store.cache and path.name not in referenced and path.is_file():
            path.unlink()
            result['removed_cache'] += 1
    with store.connection() as db:
        for row in report['missing_audio_backups']:
            if not Path(row['backup_path']).is_file():
                db.execute('DELETE FROM audio_backups WHERE id=?', (row['id'],))
                result['removed_backup_records'] += 1
    for folder in report['stale_temporary']:
        path = Path(folder)
        if path.parent == store.profile and path.is_dir() and path.name.startswith(('tmp', '.mcm-')):
            shutil.rmtree(path, ignore_errors=True)
            result['removed_temporary'] += 1
    return {**result, 'backup': str(safety)}
