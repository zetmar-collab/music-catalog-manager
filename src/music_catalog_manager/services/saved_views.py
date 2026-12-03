"""Named library filters and layout presets; no database schema migration."""
import copy
from music_catalog_manager.services.library import KEYS, Library


def validate(store, view):
    if not isinstance(view, dict):
        raise ValueError('Invalid saved view')
    options = view.get('options', {})
    if options.get('sort', 'title') not in KEYS or not isinstance(options.get('query', ''), str):
        raise ValueError('Invalid saved view')
    Library(store).where(**{k: options[k] for k in ('query', 'filters', 'quick', 'duplicates', 'playlist') if k in options})
    return copy.deepcopy(view)


def lists(store):
    return store.setting('saved_views', {})


def save(store, name, view):
    name = name.strip()
    if not name or len(name) > 100:
        raise ValueError('View name is required (maximum 100 characters)')
    items = lists(store)
    if len(items) >= 100 and name not in items:
        raise ValueError('Maximum 100 saved views')
    items[name] = validate(store, view)
    store.set_setting('saved_views', items)


def remove(store, name):
    items = lists(store)
    items.pop(name, None)
    store.set_setting('saved_views', items)
