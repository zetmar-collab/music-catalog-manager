"""Session records include identity hints so reused SQLite IDs cannot play new files."""
import json
from typing import Any


def save(store, queue, current, position, context=None):
    records = [{k: r.get(k) for k in ('id', 'path', 'file_key', 'sha256')} for r in queue]
    store.set_setting('playback_session', dict(queue=records, current=current,
                      position=max(0, int(position)), context=context))


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        from music_catalog_manager.services.musicbrainz import Cancelled
        raise Cancelled()


def load(store, cancel=None):
    """Raise Cancelled instead of returning an empty queue, so callers never discard a session."""
    data = store.setting('playback_session', {})
    if not isinstance(data, dict):
        return [], -1, 0, None
    hints = [h for h in data.get('queue', []) if isinstance(h, dict)]
    wanted: list[int] = sorted({h['id'] for h in hints if isinstance(h.get('id'), int)})
    rows: dict[int, dict[str, Any]] = {}
    with store.connection() as db:
        if cancel is not None:
            db.set_progress_handler(lambda: int(cancel.is_set()), 1000)
        for start in range(0, len(wanted), 500):
            check_cancel(cancel)
            chunk = wanted[start:start + 500]
            query = 'SELECT t.*,a.path AS artwork FROM tracks t LEFT JOIN artwork a ON a.track_id=t.id WHERE t.id IN (' + ','.join('?' * len(chunk)) + ')'
            rows.update({r['id']: dict(r) for r in db.execute(query, chunk)})
    queue: list[dict[str, Any]] = []
    current = -1
    for index, hint in enumerate(data.get('queue', [])):
        check_cancel(cancel)
        row = rows.get(hint['id']) if isinstance(hint, dict) and isinstance(hint.get('id'), int) else None
        if row is None:
            continue
        same_identity = (hint.get('file_key') and hint['file_key'] == row['file_key']) or (hint.get('sha256') and hint['sha256'] == row['sha256'])
        if not same_identity and (hint.get('path') != row['path'] or hint.get('file_key') != row['file_key']):
            continue
        if index == data.get('current'):
            current = len(queue)
        row = dict(row)
        row['tags'] = json.loads(row['tags'])
        queue.append(row)
    return queue, (current if current >= 0 else (0 if queue else -1)), (data.get('position', 0) if current >= 0 else 0), data.get('context')


def reconcile(store, records, current):
    """Keep queue records still pointing at the same file (path or file identity); return fresh rows."""
    ids = sorted({r['id'] for r in records})
    fresh: dict[int, dict[str, Any]] = {}
    with store.connection() as db:
        for start in range(0, len(ids), 500):
            chunk = ids[start:start + 500]
            query = 'SELECT t.*,a.path AS artwork FROM tracks t LEFT JOIN artwork a ON a.track_id=t.id WHERE t.id IN (' + ','.join('?' * len(chunk)) + ')'
            fresh.update({r['id']: dict(r) for r in db.execute(query, chunk)})
    kept: list[dict[str, Any]] = []
    position = -1
    for index, record in enumerate(records):
        row = fresh.get(record['id'])
        if row is None or (row['path'] != record.get('path') and row['file_key'] != record.get('file_key')):
            continue
        if index == current:
            position = len(kept)
        row = dict(row)
        row['tags'] = json.loads(row['tags'])
        kept.append(row)
    return kept, position
