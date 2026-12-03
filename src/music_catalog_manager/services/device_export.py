"""Copy tracks and an M3U8 playlist to a device folder. Never overwrites or deletes anything."""
import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from music_catalog_manager.services.rename import safe_name


def component(value, fallback):
    try:
        return safe_name(value or fallback, '')[:120].rstrip('. ') or fallback
    except ValueError:
        return fallback


def file_name(value, suffix, fallback):
    try:
        return safe_name(value, suffix)
    except ValueError:
        return safe_name(fallback, suffix)


def relative_target(track, layout):
    tags, source = track['tags'], Path(track['path'])
    title = tags.get('title') or source.stem
    if layout == 'flat':
        artist = tags.get('artist')
        return Path(file_name(f'{artist} - {title}' if artist else title, source.suffix.lower(), source.stem))
    try:
        number = int((tags.get('tracknumber') or '0').split('/')[0])
    except ValueError:
        number = 0
    name = f'{number:02} {title}' if number else title
    return Path(component(tags.get('albumartist') or tags.get('artist'), 'Unknown artist'),
                component(tags.get('album'), 'Unknown album'), file_name(name, source.suffix.lower(), source.stem))


def unique(path, taken):
    candidate, index = path, 2
    while candidate.as_posix().casefold() in taken:
        candidate = path.with_name(f'{path.stem} ({index}){path.suffix}')
        index += 1
    taken.add(candidate.as_posix().casefold())
    return candidate


def plan(tracks, target, layout='album', name='Music Catalog'):
    if layout not in ('album', 'flat'):
        raise ValueError('Unknown layout')
    target = Path(target)
    files: list[dict] = []
    missing: list[str] = []
    taken: set[str] = set()
    sources: dict[str, str] = {}
    total = 0
    for track in tracks:
        source = Path(track['path'])
        if not source.is_file():
            missing.append(str(source))
            continue
        # The same file repeated in a playlist is copied once.
        if str(source) in sources:
            files.append(dict(source=str(source), relative=sources[str(source)], duplicate=True))
            continue
        relative = unique(relative_target(track, layout), taken)
        sources[str(source)] = relative.as_posix()
        total += source.stat().st_size
        files.append(dict(source=str(source), relative=relative.as_posix(), duplicate=False,
                          duration=int(track.get('duration') or 0),
                          label=(track['tags'].get('artist', '') + ' - ' + track['tags'].get('title', '')).strip(' -')))
    playlist = Path(file_name(name, '.m3u8', 'Music Catalog'))
    while (target / playlist).exists():
        playlist = playlist.with_name(playlist.stem + ' (new).m3u8')
    return dict(target=str(target), files=files, missing=missing, bytes=total, playlist=str(target / playlist))


def same_file(left, right):
    if left.stat().st_size != right.stat().st_size:
        return False
    digests = []
    for path in (left, right):
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        digests.append(digest.hexdigest())
    return digests[0] == digests[1]


def conflicts(plan, cancel=None):
    from music_catalog_manager.services.backup import check_cancel
    result = []
    for item in plan['files']:
        check_cancel(cancel)
        target = Path(plan['target']) / item['relative']
        if not item['duplicate'] and target.exists() and (not target.is_file() or not same_file(Path(item['source']), target)):
            result.append(dict(id=item['relative'], source=item['source'], destination=str(target)))
    return result


def resolve(plan, choices):
    """Resolve reviewed collisions without overwriting, preserving repeated playlist entries."""
    import copy
    result = copy.deepcopy(plan)
    target = Path(plan['target'])
    taken = {f['relative'].casefold() for f in plan['files']}
    mapping = {}
    files = []
    for item in result['files']:
        original = item['relative']
        policy = choices.get(original)
        if policy == 'skip':
            continue
        if policy == 'rename':
            if original not in mapping:
                base, index = Path(original), 2
                while True:
                    candidate = base.with_name(file_name(f'{base.stem} ({index})', base.suffix, 'Track'))
                    key = candidate.as_posix()
                    if key.casefold() not in taken and not (target / candidate).exists():
                        mapping[original] = key
                        taken.add(key.casefold())
                        break
                    index += 1
            item['relative'] = mapping[original]
        files.append(item)
    result['files'] = files
    result['bytes'] = sum(Path(f['source']).stat().st_size for f in files if not f['duplicate'])
    return result


def execute(plan, cancel=None, progress=None):
    from music_catalog_manager.services.backup import check_cancel
    target = Path(plan['target'])
    target.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(target).free < plan['bytes'] + 16 * 1024 * 1024:
        raise OSError('Insufficient free space on the device')
    copied = skipped = 0
    lines = ['#EXTM3U']
    for index, item in enumerate(plan['files']):
        check_cancel(cancel)
        if not item['duplicate']:
            source, destination = Path(item['source']), target / item['relative']
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                if not same_file(source, destination):
                    raise FileExistsError(str(destination))
                skipped += 1
            else:
                fd, temporary = tempfile.mkstemp(prefix='.mcm-copy-', dir=destination.parent)
                os.close(fd)
                try:
                    shutil.copyfile(source, temporary)
                    os.rename(temporary, destination)
                finally:
                    Path(temporary).unlink(missing_ok=True)
                copied += 1
        else:
            item = next(f for f in plan['files'] if f['relative'] == item['relative'] and not f['duplicate'])
        lines.append(f"#EXTINF:{item.get('duration', 0)},{item.get('label', '')}".replace('\n', ' '))
        lines.append(item['relative'].replace('/', '\\') if os.name == 'nt' else item['relative'])
        if progress:
            progress(dict(files=index + 1, total=len(plan['files'])))
    playlist = Path(plan['playlist'])
    fd, temporary = tempfile.mkstemp(prefix='.mcm-playlist-', dir=target)
    with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as out:
        out.write('\n'.join(lines) + '\n')
    try:
        os.rename(temporary, playlist)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return dict(copied=copied, skipped=skipped, playlist=str(playlist))
