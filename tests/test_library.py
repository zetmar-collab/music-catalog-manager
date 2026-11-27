import json
from PySide6.QtCore import Qt
from music_catalog_manager.services.library import Library
from music_catalog_manager.ui.models import TrackModel


def test_unicode_search_sort_and_duplicates(store):
    with store.connection() as db:
        for i, artist in enumerate(('Żółć', 'Łódź', 'ŻÓŁĆ')):
            db.execute('INSERT INTO tracks(path,format,duration,sha256,tags) VALUES(?,?,?,?,?)',
                       (f'c:/m/{i}.mp3', 'MP3', 3 - i, 'same' if i != 1 else 'other', json.dumps({'artist': artist, 'title': str(i)})))
    library = Library(store)
    rows, count = library.page(query='żółć', sort='duration')
    assert count == 2 and [r['tags']['title'] for r in rows] == ['2', '0']
    assert library.page(filters={'artist': 'łÓDŹ'})[1] == 1
    assert library.page(duplicates=True)[1] == 2
    model = TrackModel()
    model.replace(rows)
    assert model.index(0, 5).data(Qt.UserRole) == 1
