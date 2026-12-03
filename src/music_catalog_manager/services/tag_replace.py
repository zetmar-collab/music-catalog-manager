"""Find and replace inside catalog tags: preview first, apply as one undoable operation."""
import re
import uuid
import multiprocessing
import time

from music_catalog_manager.database.store import WRITABLE_FIELDS

FIELDS = WRITABLE_FIELDS
MAX_PATTERN = 500
REGEX_TIMEOUT = 2.0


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
    from music_catalog_manager.services.backup import check_cancel
    process = connection = None
    def receive(timeout):
        assert connection is not None
        deadline = time.monotonic() + timeout
        while not connection.poll(0.02):
            check_cancel(cancel)
            if time.monotonic() >= deadline:
                raise ValueError('Regular expression timed out. Simplify the expression and preview again.')
        check_cancel(cancel)
        status, text = connection.recv()
        if status == 'error':
            raise ValueError('Invalid regular expression replacement: ' + text)
        return text
    try:
        if rule.get('regex'):
            from music_catalog_manager.services.regex_worker import run
            context = multiprocessing.get_context('spawn')
            connection, child = context.Pipe()
            process = context.Process(target=run, args=(child, pattern.pattern, pattern.flags, value), daemon=True)
            process.start()
            child.close()
            receive(10)  # Interpreter startup, separate from the per-value regex budget.
        for track in tracks:
            check_cancel(cancel)
            before = track['tags'].get(rule['field'], '')
            if not before:
                continue
            if connection is not None:
                connection.send(before)
                after = receive(REGEX_TIMEOUT)
            else:
                after = pattern.sub(value, before)
            if after != before:
                result.append(dict(id=track['id'], path=track['path'], before=before, after=after))
    finally:
        if process is not None:
            if process.is_alive():
                process.terminate()
            process.join(1)
            process.close()
        if connection is not None:
            connection.close()
    return result


def apply(store, items, field, cancel=None, progress=None):
    if field not in FIELDS:
        raise ValueError('Unknown field')
    operation_id = uuid.uuid4().hex
    from music_catalog_manager.services.backup import check_cancel
    for index, item in enumerate(items):
        check_cancel(cancel)
        store.edit([item['id']], {field: item['after']}, operation_id)
        if progress:
            progress(dict(processed=index + 1, total=len(items)))
    return len(items)
