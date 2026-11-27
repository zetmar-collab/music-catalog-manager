"""Search syntax such as `artist:Queen year:>1990 format:flac is:favorite` compiled to smart playlist rules."""
import shlex

ALIASES = {'title': 'title', 'artist': 'artist', 'album': 'album', 'albumartist': 'albumartist', 'genre': 'genre',
           'date': 'date', 'year': 'date', 'composer': 'composer', 'comment': 'comment', 'format': 'format',
           'track': 'tracknumber', 'disc': 'discnumber', 'isrc': 'isrc', 'duration': 'duration', 'plays': 'plays',
           'played': 'days_since_played', 'tytul': 'title', 'wykonawca': 'artist', 'gatunek': 'genre', 'rok': 'date'}
FLAGS = {'favorite': ('favorite', 'equals', '1'), 'ulubione': ('favorite', 'equals', '1'),
         'unavailable': ('available', 'equals', '0'), 'pending': ('dirty', 'equals', '1'),
         'noartwork': ('artwork', 'empty', '')}


def tokens(text):
    try:
        return shlex.split(text, posix=True)
    except ValueError:
        # An unmatched quote: fall back to whitespace splitting.
        return text.split()


def parse(text):
    """Return (free text, rules). Unknown `word:value` tokens stay part of the free text."""
    free, rules = [], []
    for token in tokens(text or ''):
        field, separator, value = token.partition(':')
        key = field.casefold()
        if separator and key == 'is' and value.casefold() in FLAGS:
            name, operator, expected = FLAGS[value.casefold()]
            rules.append(dict(field=name, operator=operator, value=expected))
        elif separator and key in ALIASES and value:
            operator = 'contains'
            if value[0] in '<>' and len(value) > 1:
                operator, value = ('greater' if value[0] == '>' else 'less'), value[1:]
                try:
                    float(value)
                except ValueError:
                    free.append(token)
                    continue
            elif value[0] == '=' and len(value) > 1:
                operator, value = 'equals', value[1:]
            rules.append(dict(field=ALIASES[key], operator=operator, value=value))
        else:
            free.append(token)
    if not rules:
        # Plain searches (including Windows paths with backslashes) stay exactly as typed.
        return text or '', []
    return ' '.join(free), rules[:20]


def to_smart_playlist(text):
    free, rules = parse(text)
    if free.strip():
        raise ValueError('Only field searches (for example artist:Name) can be saved as a smart playlist')
    if not rules:
        raise ValueError('Enter at least one field search')
    return dict(mode='all', rules=rules)
