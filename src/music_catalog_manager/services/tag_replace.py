"""Find and replace inside catalog tags: preview first, apply as one undoable operation."""
import re
import uuid

from music_catalog_manager.database.store import WRITABLE_FIELDS

FIELDS = WRITABLE_FIELDS
MAX_PATTERN = 500


def compile_rule(rule):
    if rule.get('field') not in FIELDS:
        raise ValueError('Unknown field')
    find = rule.get('find', '')
    if not find or len(find) > MAX_PATTERN or len(rule.get('replace', '')) > MAX_PATTERN:
        raise ValueError('Search text is required (maximum 500 characters)')
    pattern = find if rule.get('regex') else re.escape(find)
    if rule.get('whole'):
        pattern = r'\A(?:' + pattern + r')\Z'
    try:
        return re.compile(pattern, 0 if rule.get('case') else re.IGNORECASE)
    except re.error as exc:
        raise ValueError('Invalid regular expression: ' + str(exc)) from exc


def replacement(rule):
    # Literal replacement text must not be interpreted as group references.
    return rule.get('replace', '') if rule.get('regex') else (lambda match: rule.get('replace', ''))


def plan(tracks, rule, cancel=None):
    pattern, value = compile_rule(rule), replacement(rule)
    result = []
    for track in tracks:
        if cancel is not None and cancel.is_set():
            from music_catalog_manager.services.musicbrainz import Cancelled
            raise Cancelled()
        before = track['tags'].get(rule['field'], '')
        if not before:
            continue
        after = pattern.sub(value, before)
        if after != before:
            result.append(dict(id=track['id'], path=track['path'], before=before, after=after))
    return result


def apply(store, items, field):
    if field not in FIELDS:
        raise ValueError('Unknown field')
    operation_id = uuid.uuid4().hex
    for item in items:
        store.edit([item['id']], {field: item['after']}, operation_id)
    return len(items)
