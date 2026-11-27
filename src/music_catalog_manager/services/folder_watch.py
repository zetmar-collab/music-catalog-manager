"""Background reconciliation supplements filesystem notifications and detects missed writes."""
import os
from pathlib import Path
from music_catalog_manager.database.store import normalized
from music_catalog_manager.paths import windows_path
from music_catalog_manager.services.backup import check_cancel
from music_catalog_manager.services.metadata import EXTENSIONS

INTERVALS = (60, 120, 300, 900)


def from_catalog(store, roots):
    """Known file state from the catalog: the first poll compares with it instead of rescanning everything."""
    wanted = {r['id'] for r in roots}
    with store.connection() as db:
        return {r['path']: (r['mtime'], r['size'], r['root_id']) for r in db.execute('SELECT path,mtime,size,root_id FROM tracks')
                if r['root_id'] in wanted}


def snapshot(roots, previous=None, cancel=None, catalog=False):
    """Return (state, scopes, errors). With catalog=True, previous holds only files (no directories)."""
    state, errors = {}, []
    offline = []
    for root in roots:
        base = normalized(root['path'])
        if not Path(windows_path(base)).is_dir():
            # An unplugged drive is not a mass deletion; keep the previous view of this root.
            offline.append(Path(windows_path(base)))
            continue
        def unreadable(exc):
            errors.append(str(exc))
            # Keep the old subtree when access is denied: don't invent removals.
            if previous and exc.filename and not isinstance(exc, (FileNotFoundError, NotADirectoryError)):
                prefix = normalized(exc.filename)
                state.update({p: value for p, value in previous.items() if Path(windows_path(p)).is_relative_to(Path(windows_path(prefix)))})
        for folder, dirs, files in os.walk(windows_path(base), followlinks=False, onerror=unreadable):
            check_cancel(cancel)
            dirs[:] = [d for d in dirs if not Path(folder, d).is_symlink() and not Path(folder, d).is_junction()]
            state[normalized(folder)] = ('directory', root['id'])
            for name in files:
                path = Path(folder, name)
                if path.suffix.lower() not in EXTENSIONS or path.is_symlink():
                    continue
                try:
                    st = path.stat()
                    state[normalized(path)] = (st.st_mtime_ns, st.st_size, root['id'])
                except OSError as exc:
                    unreadable(exc)
    if previous and offline:
        state.update({p: v for p, v in previous.items() if any(Path(windows_path(p)).is_relative_to(o) for o in offline)})
    changed: dict[int, set[str]] = {}
    if previous is not None:
        for path in state.keys() | previous.keys():
            now, before = state.get(path), previous.get(path)
            if catalog and ((now and now[0] == 'directory') or (before and before[0] == 'directory')):
                continue
            # Nested roots may report the owner differently; compare file facts only.
            if now is not None and before is not None and now[:-1] == before[:-1]:
                continue
            info = now or before
            rid = info[-1]
            folder = path if info[0] == 'directory' else str(Path(windows_path(path)).parent)
            changed.setdefault(rid, set()).add(normalized(folder))
    # Scan a changed ancestor only once when a subtree has appeared or disappeared.
    scopes = {rid: [p for p in paths if not any(p != other and Path(windows_path(p)).is_relative_to(Path(windows_path(other))) for other in paths)]
              for rid, paths in changed.items()}
    return state, scopes, errors
