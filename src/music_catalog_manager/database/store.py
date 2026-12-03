import json
import os
import sqlite3
import stat
import uuid
from contextlib import contextmanager
from pathlib import Path
from music_catalog_manager.paths import windows_path, plain_path

FIELDS = ('title', 'artist', 'album', 'albumartist', 'genre', 'date', 'tracknumber', 'discnumber', 'composer', 'comment')
WRITABLE_FIELDS = FIELDS + ('musicbrainz_recordingid', 'musicbrainz_albumid', 'isrc')

SCHEMA_VERSION = 3
MIGRATIONS = {
    1: '''
CREATE TABLE library_roots(id INTEGER PRIMARY KEY,path TEXT NOT NULL UNIQUE);
CREATE TABLE tracks(id INTEGER PRIMARY KEY,root_id INTEGER REFERENCES library_roots(id),
  path TEXT NOT NULL UNIQUE,size INTEGER,mtime INTEGER,file_key TEXT,sha256 TEXT,
  format TEXT,duration REAL,bitrate INTEGER,tags TEXT NOT NULL DEFAULT '{}',
  available INTEGER NOT NULL DEFAULT 1,seen TEXT, dirty INTEGER NOT NULL DEFAULT 0);
CREATE INDEX track_identity ON tracks(file_key);
CREATE INDEX track_hash ON tracks(sha256);
CREATE INDEX track_root ON tracks(root_id);
CREATE TABLE artwork(id INTEGER PRIMARY KEY,track_id INTEGER REFERENCES tracks(id) ON DELETE CASCADE,
  path TEXT NOT NULL,source TEXT,release_id TEXT, UNIQUE(track_id));
CREATE TABLE scan_jobs(id INTEGER PRIMARY KEY,root_id INTEGER REFERENCES library_roots(id),
  started TEXT DEFAULT CURRENT_TIMESTAMP,finished TEXT,stats TEXT,cancelled INTEGER DEFAULT 0);
CREATE TABLE operation_history(id INTEGER PRIMARY KEY,kind TEXT,track_id INTEGER,
  before_data TEXT,after_data TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP,undone INTEGER DEFAULT 0);
CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
PRAGMA user_version=1;
''',
    2: '''
BEGIN IMMEDIATE;
ALTER TABLE operation_history ADD COLUMN operation_id TEXT;
CREATE INDEX history_operation ON operation_history(operation_id);
CREATE TABLE audio_backups(id INTEGER PRIMARY KEY,track_id INTEGER REFERENCES tracks(id),
  original_path TEXT NOT NULL,backup_path TEXT NOT NULL,sha256 TEXT NOT NULL,
  created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE playlists(id INTEGER PRIMARY KEY,name TEXT NOT NULL UNIQUE);
CREATE TABLE playlist_tracks(playlist_id INTEGER REFERENCES playlists(id) ON DELETE CASCADE,
  track_id INTEGER REFERENCES tracks(id) ON DELETE CASCADE,position INTEGER NOT NULL,
  PRIMARY KEY(playlist_id,position));
PRAGMA user_version=2;
COMMIT;
''',
    3: '''
BEGIN IMMEDIATE;
ALTER TABLE tracks ADD COLUMN favorite INTEGER NOT NULL DEFAULT 0;
CREATE TABLE plays(id INTEGER PRIMARY KEY,track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
  played TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,seconds REAL NOT NULL DEFAULT 0);
CREATE INDEX plays_track ON plays(track_id);
PRAGMA user_version=3;
COMMIT;
''',
}


def apply_migrations(db, start, target):
    """Upgrade step by step; validation builds reference schemas with the same steps."""
    for version in range(start + 1, target + 1):
        db.executescript(MIGRATIONS[version])


def owner(path, roots):
    """The deepest registered ancestor owns a file, regardless of scan order."""
    target = Path(windows_path(path))
    matches = [r for r in roots if target.is_relative_to(Path(windows_path(r['path'])))]
    return max(matches, key=lambda r: len(Path(r['path']).parts))['id'] if matches else None


def normalized(path):
    value = os.path.normcase(plain_path(Path(windows_path(path)).resolve()))
    return windows_path(value) if os.name == 'nt' and len(value) >= 240 else value


class Store:
    def __init__(self, profile, backup_before_upgrade=True):
        self.backup_before_upgrade = backup_before_upgrade
        self.profile = Path(profile)
        self.profile.mkdir(parents=True, exist_ok=True)
        self.cache = self.profile / 'artwork'
        self.cache.mkdir(exist_ok=True)
        self.path = self.profile / 'library.sqlite'
        self.migrate()
        from music_catalog_manager.services.playlist_revisions import retire_legacy
        retire_legacy(self)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.create_function('CASEFOLD', 1, lambda x: (x or '').casefold(), deterministic=True)
        try:
            with db:
                yield db
        finally:
            db.close()

    def migrate(self):
        with self.connection() as db:
            version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ValueError('Unsupported database schema')
        if 0 < version < SCHEMA_VERSION and self.backup_before_upgrade:
            # Older application versions cannot open an upgraded profile: keep a restorable copy.
            from datetime import datetime
            from music_catalog_manager.services import backup
            backup.create(self, self.profile / f'before-schema-{SCHEMA_VERSION}-{datetime.now():%Y%m%d-%H%M%S-%f}.zip')
        with self.connection() as db:
            apply_migrations(db, version, SCHEMA_VERSION)

    def setting(self, key, default=None):
        with self.connection() as db:
            row = db.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key, value):
        with self.connection() as db:
            db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)', (key, json.dumps(value)))

    def roots(self):
        with self.connection() as db:
            return [dict(r) for r in db.execute('SELECT * FROM library_roots ORDER BY path')]

    def add_root(self, path):
        path = normalized(path)
        with self.connection() as db:
            db.execute('INSERT OR IGNORE INTO library_roots(path) VALUES(?)', (path,))
            self.reconcile_roots(db)
            return db.execute('SELECT id FROM library_roots WHERE path=?', (path,)).fetchone()[0]

    def reconcile_roots(self, db):
        roots = [dict(r) for r in db.execute('SELECT * FROM library_roots')]
        changes = [(owner(r['path'], roots), r['id']) for r in db.execute('SELECT id,path FROM tracks')]
        db.executemany('UPDATE tracks SET root_id=? WHERE id=?', changes)

    def tracks(self):
        with self.connection() as db:
            rows = [dict(r) for r in db.execute('SELECT t.*,a.path AS artwork FROM tracks t LEFT JOIN artwork a ON a.track_id=t.id')]
        for row in rows:
            row['tags'] = json.loads(row['tags'])
        return rows

    def track(self, track_id):
        with self.connection() as db:
            row = db.execute('SELECT t.*,a.path AS artwork FROM tracks t LEFT JOIN artwork a ON a.track_id=t.id WHERE t.id=?', (track_id,)).fetchone()
        if row is None:
            raise KeyError(track_id)
        result = dict(row)
        result['tags'] = json.loads(result['tags'])
        return result

    def edit(self, ids, changes, operation_id=None):
        if set(changes) - set(WRITABLE_FIELDS):
            raise ValueError('Unknown field')
        operation_id = operation_id or uuid.uuid4().hex
        with self.connection() as db:
            for tid in ids:
                row = db.execute('SELECT tags FROM tracks WHERE id=?', (tid,)).fetchone()
                if row is None:
                    raise KeyError(f'Track {tid} is no longer in the catalog')
                before = row[0]
                tags = json.loads(before)
                tags.update(changes)
                after = json.dumps(tags, ensure_ascii=False)
                db.execute('UPDATE tracks SET tags=?,dirty=1 WHERE id=?', (after, tid))
                db.execute('INSERT INTO operation_history(kind,track_id,before_data,after_data,operation_id) VALUES(?,?,?,?,?)',
                           ('edit', tid, before, after, operation_id))
        return operation_id

    def undo(self):
        with self.connection() as db:
            row = db.execute("SELECT * FROM operation_history WHERE kind='edit' AND undone=0 ORDER BY id DESC LIMIT 1").fetchone()
            if not row:
                return False
            rows = db.execute("SELECT * FROM operation_history WHERE kind='edit' AND undone=0 AND operation_id=? ORDER BY id DESC", (row['operation_id'],)).fetchall() if row['operation_id'] else [row]
            for item in rows:
                db.execute('UPDATE tracks SET tags=?,dirty=1 WHERE id=?', (item['before_data'], item['track_id']))
                db.execute('UPDATE operation_history SET undone=1 WHERE id=?', (item['id'],))
        return True

    def undo_count(self):
        with self.connection() as db:
            row = db.execute("SELECT id,operation_id FROM operation_history WHERE kind='edit' AND undone=0 ORDER BY id DESC LIMIT 1").fetchone()
            return db.execute("SELECT COUNT(DISTINCT track_id) FROM operation_history WHERE kind='edit' AND undone=0 AND operation_id=?", (row['operation_id'],)).fetchone()[0] if row and row['operation_id'] else int(row is not None)

    def log(self, kind, tid=None, before=None, after=None):
        with self.connection() as db:
            db.execute('INSERT INTO operation_history(kind,track_id,before_data,after_data) VALUES(?,?,?,?)',
                       (kind, tid, json.dumps(before), json.dumps(after)))

    def mark_availability(self, root_id=None, cancel=None, folders=None):
        with self.connection() as db:
            rows = db.execute('SELECT id,path FROM tracks' + (' WHERE root_id=?' if root_id is not None else ''),
                              (root_id,) if root_id is not None else ()).fetchall()
            for row in rows:
                if cancel is not None and cancel.is_set():
                    break
                if folders is not None and not any(Path(windows_path(row['path'])).is_relative_to(Path(windows_path(p))) for p in folders):
                    continue
                try:
                    available = stat.S_ISREG(Path(row['path']).stat().st_mode)
                except (FileNotFoundError, NotADirectoryError):
                    available = False
                except OSError:
                    continue
                db.execute('UPDATE tracks SET available=? WHERE id=?', (int(available), row['id']))

    def relink(self, root_id, new_path):
        new_path = Path(new_path).resolve()
        with self.connection() as db:
            old = Path(db.execute('SELECT path FROM library_roots WHERE id=?', (root_id,)).fetchone()[0])
            rows = db.execute('SELECT id,path FROM tracks WHERE root_id=?', (root_id,)).fetchall()
            for row in rows:
                relative = Path(windows_path(row['path'])).relative_to(Path(windows_path(old)))
                target = Path(windows_path(new_path)) / relative
                db.execute('UPDATE tracks SET path=?,available=? WHERE id=?', (normalized(target), int(target.is_file()), row['id']))
            db.execute('UPDATE library_roots SET path=? WHERE id=?', (normalized(new_path), root_id))
            self.reconcile_roots(db)
