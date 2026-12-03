"""A disposable process confines Python regex backtracking to a bounded worker."""
import re


def run(connection, pattern, flags, replacement):
    try:
        compiled = re.compile(pattern, flags)
        connection.send(('ready', ''))
        while True:
            value = connection.recv()
            if value is None:
                return
            try:
                connection.send(('ok', compiled.sub(replacement, value)))
            except (re.error, IndexError) as exc:
                connection.send(('error', str(exc)))
    except (EOFError, BrokenPipeError):
        pass
    finally:
        connection.close()
