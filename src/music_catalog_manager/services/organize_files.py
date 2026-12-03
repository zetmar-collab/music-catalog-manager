"""Move audio files into a folder template inside a library folder, with preview, rollback and undo."""
import json
import os
import shutil
import string
import uuid
from pathlib import Path

from music_catalog_manager.database.store import normalized, owner
from music_catalog_manager.paths import windows_path
from music_catalog_manager.services.metadata import EXTENSIONS
from music_catalog_manager.services.rename import safe_name

DEFAULT_TEMPLATE = '{albumartist}/{album}/{track:02} {title}'
FALLBACKS = {'albumartist': 'Unknown artist', 'artist': 'Unknown artist', 'album': 'Unknown album', 'genre': 'Unknown genre',
             'date': 'Unknown date', 'composer': 'Unknown composer'}
SETTING = 'last_organize'


def values(track):
    tags = dict(track['tags'])
    result: dict[str, object] = {k: v for k, v in tags.items() if isinstance(v, str)}
    result['albumartist'] = tags.get('albumartist') or tags.get('artist', '')
    result['title'] = tags.get('title') or Path(track['path']).stem
    for key, fallback in FALLBACKS.items():
        result[key] = result.get(key) or fallback
    try:
        result['track'] = int((tags.get('tracknumber') or '0').split('/')[0] or 0)
    except ValueError:
        result['track'] = 0
    return result


def render(template, track):
    # ':' is allowed for {track:02}; drive letters in literal text are made safe by safe_name.
    if len(template) > 256 or '\\' in template or template.startswith('/'):
        raise ValueError('Use a relative template with "/" between folders')
    parts = [p for p in template.split('/')]
    if any(not p.strip() or p.strip() in ('.', '..') for p in parts):
        raise ValueError('Empty or relative folder names are not allowed')
    data = values(track)
    rendered = []
    for part in parts:
        for _, key, spec, conversion in string.Formatter().parse(part):
            if key and (key not in data or '.' in key or '[' in key or conversion):
                raise ValueError('Unknown template field: ' + key)
            if spec and (key != 'track' or spec not in ('02', '03', '02d', '03d')):
                raise ValueError('Unsupported template formatting')
        rendered.append(part.format_map(data))
    suffix = Path(track['path']).suffix
    folders = [safe_name(p, '') for p in rendered[:-1]]
    return Path(*folders, safe_name(rendered[-1], suffix)) if folders else Path(safe_name(rendered[-1], suffix))


def preview(tracks, template, target, roots, resolution=None):
    target = Path(target).absolute()
    if owner(normalized(target), roots) is None:
        raise ValueError('Choose a target folder inside a registered library folder')
    moves, taken, unchanged, conflicts = [], set(), 0, []
    for track in tracks:
        source = Path(track['path'])
        destination = target / render(template, track)
        if normalized(destination) == normalized(source):
            unchanged += 1
            continue
        key = normalized(destination)
        if key in taken or Path(windows_path(destination)).exists():
            conflicts.append(dict(id=track['id'], source=str(source), destination=str(destination)))
            policy = resolution.get(str(track['id'])) if isinstance(resolution, dict) else resolution
            if policy in ('report', 'skip'):
                continue
            if policy != 'rename':
                raise FileExistsError(str(destination))
            base, index = destination, 2
            while key in taken or Path(windows_path(destination)).exists():
                destination = base.with_name(safe_name(f'{base.stem} ({index})', base.suffix))
                key, index = normalized(destination), index + 1
        taken.add(key)
        moves.append((track['id'], source, destination))
    # folder.jpg follows only when every audio file of its folder moves to the same new folder.
    extras = []
    by_folder: dict[Path, set[tuple[str, Path]]] = {}
    for _, source, destination in moves:
        by_folder.setdefault(source.parent, set()).add((source.name.casefold(), destination.parent))
    for folder, entries in by_folder.items():
        audio = {p.name.casefold() for p in folder.iterdir() if p.suffix.lower() in EXTENSIONS} if folder.is_dir() else set()
        targets = {d for _, d in entries}
        image = folder / 'folder.jpg'
        if image.is_file() and len(targets) == 1 and audio == {n for n, _ in entries}:
            destination = next(iter(targets)) / 'folder.jpg'
            if not destination.exists() and normalized(destination) not in taken:
                extras.append((image, destination))
    return dict(moves=moves, extras=extras, unchanged=unchanged, template=template, conflicts=conflicts)


def move(source, destination):
    """Never overwrite; across volumes copy, verify size, then remove the source."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(str(destination))
    try:
        os.rename(source, destination)
    except OSError as exc:
        if getattr(exc, 'winerror', None) != 17 and exc.errno != 18:
            raise
        temporary = destination.with_name('.mcm-move-' + uuid.uuid4().hex + destination.suffix)
        shutil.copy2(source, temporary)
        if temporary.stat().st_size != source.stat().st_size:
            temporary.unlink()
            raise OSError('Copy verification failed: ' + str(source))
        os.rename(temporary, destination)
        source.unlink()


def execute(store, plan, cancel=None, progress=None):
    from music_catalog_manager.services.backup import check_cancel
    for _, source, destination in plan['moves']:
        if not source.is_file():
            raise FileNotFoundError(str(source))
        if destination.exists():
            raise FileExistsError(str(destination))
    operation_id = uuid.uuid4().hex
    done, extras = [], []
    roots = store.roots()
    try:
        with store.connection() as db:
            for index, (tid, source, destination) in enumerate(plan['moves']):
                check_cancel(cancel)
                move(source, destination)
                done.append((tid, source, destination))
                st = destination.stat()
                path = normalized(destination)
                db.execute('UPDATE tracks SET path=?,root_id=?,file_key=?,available=1 WHERE id=?',
                           (path, owner(path, roots), f'{st.st_dev}:{st.st_ino}', tid))
                db.execute('INSERT INTO operation_history(kind,track_id,before_data,after_data,operation_id) VALUES(?,?,?,?,?)',
                           ('organize', tid, json.dumps(str(source)), json.dumps(str(destination)), operation_id))
                if progress:
                    progress(dict(moved=index + 1, total=len(plan['moves'])))
            for source, destination in plan['extras']:
                if source.is_file() and not destination.exists():
                    move(source, destination)
                    extras.append((source, destination))
            record = dict(id=operation_id, moves=[(tid, str(s), str(d)) for tid, s, d in done],
                          extras=[(str(s), str(d)) for s, d in extras])
            db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)', (SETTING, json.dumps(record)))
    except BaseException:
        for source, destination in reversed(extras):
            if destination.exists() and not source.exists():
                move(destination, source)
        for _, source, destination in reversed(done):
            if destination.exists() and not source.exists():
                move(destination, source)
        raise
    return len(done)


def last_operation(store):
    record = store.setting(SETTING)
    return record if isinstance(record, dict) and record.get('moves') else None


def verified(db, operation, roots):
    """The stored record is untrusted (it may come from a restored backup): accept only moves that match
    this operation's history rows, stay inside registered library folders, and folder.jpg next to them."""
    def inside(path):
        return owner(normalized(path), roots) is not None
    operation_id = operation.get('id')
    if not isinstance(operation_id, str):
        raise ValueError('Invalid file organization record')
    history = {(r['track_id'], json.loads(r['before_data']), json.loads(r['after_data'])) for r in db.execute(
        "SELECT track_id,before_data,after_data FROM operation_history WHERE kind='organize' AND operation_id=?", (operation_id,))}
    moves = []
    for item in operation.get('moves', []):
        tid, source, destination = item
        if (tid, source, destination) not in history or not inside(source) or not inside(destination):
            raise ValueError('File organization record does not match the history')
        moves.append((tid, source, destination))
    folders = {(normalized(Path(s).parent), normalized(Path(d).parent)) for _, s, d in moves}
    extras = []
    for source, destination in operation.get('extras', []):
        source, destination = Path(source), Path(destination)
        if source.name.casefold() != 'folder.jpg' or destination.name.casefold() != 'folder.jpg' \
                or (normalized(source.parent), normalized(destination.parent)) not in folders \
                or not inside(source) or not inside(destination):
            raise ValueError('File organization record does not match the history')
        extras.append((source, destination))
    return moves, extras


def undo(store, operation, cancel=None, progress=None):
    """Move files back while each one is still at its organized location; returns the number restored."""
    from music_catalog_manager.services.backup import check_cancel
    roots = store.roots()
    done, extra_done = [], []
    pending = False
    try:
        with store.connection() as db:
            moves, extras = verified(db, operation, roots)
            for tid, source, destination in reversed(moves):
                check_cancel(cancel)
                row = db.execute('SELECT path FROM tracks WHERE id=?', (tid,)).fetchone()
                if not row or row['path'] == normalized(source):
                    continue  # Removed or already restored on a previous attempt.
                if row['path'] != normalized(destination) or not Path(destination).is_file() or Path(source).exists():
                    pending = True
                    continue
                move(Path(destination), Path(source))
                done.append((Path(source), Path(destination)))
                st = Path(source).stat()
                path = normalized(source)
                db.execute('UPDATE tracks SET path=?,root_id=?,file_key=?,available=1 WHERE id=?',
                           (path, owner(path, roots), f'{st.st_dev}:{st.st_ino}', tid))
                if progress:
                    progress(dict(restored=len(done), total=len(moves)))
            if not pending:
                for source, destination in reversed(extras):
                    check_cancel(cancel)
                    if destination.is_file():
                        if source.exists():
                            pending = True
                            continue
                        move(destination, source)
                        extra_done.append((source, destination))
            check_cancel(cancel)
            if not pending:
                db.execute('DELETE FROM settings WHERE key=?', (SETTING,))
    except BaseException:
        # SQLite has rolled back: restore the same organized layout on disk as well.
        errors = []
        for source, destination in reversed(done + extra_done):
            try:
                move(source, destination)
            except OSError as exc:
                errors.append(str(exc))
        if errors:
            raise OSError('Rollback incomplete. Rescan the affected folders: ' + '; '.join(errors))
        raise
    return len(done)
