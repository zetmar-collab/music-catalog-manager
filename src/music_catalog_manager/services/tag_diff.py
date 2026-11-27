"""Field-level differences between catalog tags and the tags currently stored in audio files."""
from music_catalog_manager.database.store import WRITABLE_FIELDS
from music_catalog_manager.services import metadata


def normalize(field, value):
    value = str(value or '')
    # MP4 stores "1" as "1/0": both mean the same track number.
    if field in ('tracknumber', 'discnumber') and value.endswith('/0'):
        value = value[:-2]
    return value


def differences(tracks, cancel=None, progress=None):
    """Return ([{id, path, field, catalog, file}], [{path, error}])."""
    rows, errors = [], []
    for index, track in enumerate(tracks):
        if cancel is not None and cancel.is_set():
            from music_catalog_manager.services.musicbrainz import Cancelled
            raise Cancelled()
        try:
            actual = metadata.read(track['path'])['tags']
        except Exception as exc:
            errors.append(dict(path=track['path'], error=str(exc)))
            continue
        for field in WRITABLE_FIELDS:
            catalog, file = track['tags'].get(field, ''), actual.get(field, '')
            if normalize(field, catalog) != normalize(field, file):
                rows.append(dict(id=track['id'], path=track['path'], field=field, catalog=catalog, file=file))
        if progress:
            progress(dict(checked=index + 1, total=len(tracks)))
    return rows, errors


def group(rows, side):
    """Changes per track for the selected rows; side is 'catalog' (write to files) or 'file' (revert catalog)."""
    result: dict[int, dict[str, str]] = {}
    for row in rows:
        result.setdefault(row['id'], {})[row['field']] = row[side]
    return result


def revert(store, rows):
    """Copy file values into the catalog as one undoable operation; recompute the pending flag."""
    import uuid
    operation_id = uuid.uuid4().hex
    for track_id, changes in group(rows, 'file').items():
        store.edit([track_id], changes, operation_id)
        track = store.track(track_id)
        actual = metadata.read(track['path'])['tags']
        dirty = int(any(normalize(k, actual.get(k, '')) != normalize(k, track['tags'].get(k, '')) for k in WRITABLE_FIELDS))
        with store.connection() as db:
            db.execute('UPDATE tracks SET dirty=? WHERE id=?', (dirty, track_id))
    return operation_id
