"""Bounded local task summaries and explicit retry payloads, stored in existing settings."""
import uuid
from datetime import datetime, timezone


def rows(store):
    return store.setting('task_history', [])


def begin(store, name):
    entry = dict(id=uuid.uuid4().hex, name=name, started=datetime.now(timezone.utc).isoformat(),
                 status='running', successful=0, failed=0, errors=[], retry=[])
    entries = rows(store)
    # A previous process may have stopped before finishing a task; never auto-replay it.
    for item in entries:
        if item['status'] == 'running':
            item['status'] = 'interrupted'
    store.set_setting('task_history', (entries + [entry])[-100:])
    return entry['id']


def finish(store, task_id, result=None, error=None, cancelled=False, progress=None):
    entries = rows(store)
    entry = next((e for e in entries if e['id'] == task_id), None)
    if entry is None:
        return
    data = result if isinstance(result, dict) else {}
    errors = data.get('errors', [])
    if isinstance(errors, int):
        errors = [f'{errors} errors'] if errors else []
    if error:
        errors = [str(error)]
    successful = data.get('successful', data.get('copied', result if isinstance(result, int) else (progress or {}).get('processed', (progress or {}).get('moved', (progress or {}).get('restored', 0)))))
    entry.update(finished=datetime.now(timezone.utc).isoformat(),
                 status='cancelled' if cancelled else 'failed' if error else 'partial' if errors else 'success',
                 successful=successful,
                 failed=data.get('failed', len(errors)), errors=[str(e)[:2000] for e in errors[:200]],
                 retry=data.get('retry', [])[:250], progress=progress or {})
    store.set_setting('task_history', entries)
