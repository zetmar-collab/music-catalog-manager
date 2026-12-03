"""Write tag changes to the catalog and/or audio files without any Qt dependency."""
import uuid
from pathlib import Path

from music_catalog_manager.database.store import WRITABLE_FIELDS
from music_catalog_manager.services import audio_backups, metadata
from music_catalog_manager.services.artwork import cache_image
from music_catalog_manager.services.tag_diff import normalize


def write(store, items, disk=False, copies=True, image=None, update_catalog=True, cancel=None, progress=None, outcomes=None):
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
                dirty = int(any(normalize(k, actual.get(k, '')) != normalize(k, pending.get(k, '')) for k in WRITABLE_FIELDS))
                with store.connection() as db:
                    db.execute('UPDATE tracks SET mtime=?,size=?,sha256=NULL,dirty=?,file_key=? WHERE id=?',
                               (st.st_mtime_ns, st.st_size, dirty, f'{st.st_dev}:{st.st_ino}', track['id']))
            store.log('write' if disk else 'database', track['id'], after=changes)
        except Exception as exc:
            errors.append(Path(track['path']).name + ': ' + str(exc))
            store.log('write_error', track['id'], after=str(exc))
            if outcomes is not None:
                outcomes.append(dict(id=track['id'], path=track['path'], file_key=track.get('file_key'),
                                     changes=changes, disk=disk, copies=copies, update_catalog=update_catalog,
                                     retryable=image is None))
        if progress:
            progress({'processed': index + 1, 'total': len(items)})
    return errors


def report(store, items, disk=False, copies=True, image=None, update_catalog=True, cancel=None, progress=None):
    failures: list[dict] = []
    processed = [0]
    def advanced(value):
        processed[0] = value['processed']
        if progress:
            progress(value)
    errors = write(store, items, disk, copies, image, update_catalog, cancel, advanced, failures)
    return dict(successful=processed[0] - len(errors), failed=len(errors), errors=errors,
                retry=[f for f in failures if f['retryable']], processed=processed[0], total=len(items))
