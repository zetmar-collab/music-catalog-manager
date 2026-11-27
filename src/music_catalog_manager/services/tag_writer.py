"""Write tag changes to the catalog and/or audio files without any Qt dependency."""
import uuid
from pathlib import Path

from music_catalog_manager.database.store import WRITABLE_FIELDS
from music_catalog_manager.services import audio_backups, metadata
from music_catalog_manager.services.artwork import cache_image


def write(store, items, disk=False, copies=True, image=None, update_catalog=True, cancel=None, progress=None):
    """items: [(track, changes)]. Returns per-file error messages; other tracks continue."""
    operation_id = uuid.uuid4().hex
    errors = []
    for index, (track, changes) in enumerate(items):
        if cancel is not None and cancel.is_set():
            break
        try:
            if disk:
                backup_dir = store.profile / 'audio-backups' if copies else None
                backup_path = metadata.write_safe(track['path'], changes, image, backup_dir)
                audio_backups.register(store, track['id'], track['path'], backup_path)
            if changes and update_catalog:
                store.edit([track['id']], changes, operation_id)
            if image:
                cache_image(store, track['id'], image, 'manual')
            if disk:
                st = Path(track['path']).stat()
                pending = store.track(track['id'])['tags']
                actual = metadata.read(track['path'])['tags']
                # Pending catalog fields stay pending unless the file now holds every value.
                dirty = int(any(actual.get(k, '') != pending.get(k, '') for k in WRITABLE_FIELDS))
                with store.connection() as db:
                    db.execute('UPDATE tracks SET mtime=?,size=?,sha256=NULL,dirty=?,file_key=? WHERE id=?',
                               (st.st_mtime_ns, st.st_size, dirty, f'{st.st_dev}:{st.st_ino}', track['id']))
            store.log('write' if disk else 'database', track['id'], after=changes)
        except Exception as exc:
            errors.append(Path(track['path']).name + ': ' + str(exc))
            store.log('write_error', track['id'], after=str(exc))
        if progress:
            progress({'processed': index + 1, 'total': len(items)})
    return errors
