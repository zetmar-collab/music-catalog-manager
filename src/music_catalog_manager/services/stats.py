"""Listening statistics and favorites (schema 3). Plays are counted locally and never sent anywhere."""
import json
import time

# A play counts after half of the track or four minutes, whichever comes first.
MAX_THRESHOLD_MS = 240_000


def threshold(duration_ms):
    return min(duration_ms / 2, MAX_THRESHOLD_MS) if duration_ms > 0 else None


def record_play(store, track_id, seconds):
    with store.connection() as db:
        if db.execute('SELECT 1 FROM tracks WHERE id=?', (track_id,)).fetchone():
            return db.execute('INSERT INTO plays(track_id,seconds) VALUES(?,?)', (track_id, max(0.0, float(seconds)))).lastrowid
    return None


def update_play(store, play_id, seconds):
    with store.connection() as db:
        db.execute('UPDATE plays SET seconds=? WHERE id=?', (max(0.0, seconds), play_id))


class ListeningClock:
    """Elapsed Playing time, independent of media position, seeks and restored offsets."""
    def __init__(self):
        self.seconds = 0.0
        self.active = False
        self.last = time.monotonic()

    def tick(self, active=None):
        now = time.monotonic()
        if self.active:
            self.seconds += max(0.0, now - self.last)
        self.last = now
        if active is not None:
            self.active = active
        return self.seconds


def set_favorite(store, ids, value=True):
    with store.connection() as db:
        db.executemany('UPDATE tracks SET favorite=? WHERE id=?', ((int(bool(value)), tid) for tid in ids))


def duration_text(seconds):
    seconds = int(seconds or 0)
    return f'{seconds // 3600}:{seconds % 3600 // 60:02}:{seconds % 60:02}'


def summary(store, limit=10):
    with store.connection() as db:
        plays, seconds = db.execute('SELECT count(*),coalesce(sum(seconds),0) FROM plays').fetchone()
        favorites = db.execute('SELECT count(*) FROM tracks WHERE favorite=1').fetchone()[0]
        def described(rows):
            result = []
            for row in rows:
                tags = json.loads(row['tags'])
                result.append(dict(row) | dict(title=tags.get('title') or row['path'], artist=tags.get('artist', '')))
            return result
        top = described(db.execute('SELECT t.id,t.path,t.tags,count(*) AS plays FROM plays p JOIN tracks t ON t.id=p.track_id '
                                   'GROUP BY t.id ORDER BY plays DESC,max(p.played) DESC LIMIT ?', (limit,)))
        artists = [dict(r) for r in db.execute(
            "SELECT coalesce(nullif(json_extract(t.tags,'$.artist'),''),'?') AS artist,count(*) AS plays FROM plays p "
            'JOIN tracks t ON t.id=p.track_id GROUP BY CASEFOLD(artist) ORDER BY plays DESC LIMIT ?', (limit,))]
        recent = described(db.execute('SELECT t.id,t.path,t.tags,p.played FROM plays p JOIN tracks t ON t.id=p.track_id '
                                      'ORDER BY p.id DESC LIMIT ?', (limit * 2,)))
    return dict(plays=plays, seconds=seconds, favorites=favorites, top_tracks=top, top_artists=artists, recent=recent)
