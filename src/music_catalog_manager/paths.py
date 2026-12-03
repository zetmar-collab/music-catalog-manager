import os


def windows_path(path):
    """Extended paths work even when Windows LongPathsEnabled is disabled."""
    value = os.path.abspath(path)
    if os.name != 'nt' or value.startswith('\\\\?\\'):
        return value
    if value.startswith('\\\\'):
        return '\\\\?\\UNC\\' + value[2:]
    return '\\\\?\\' + value


def plain_path(path):
    value = str(path)
    if value.startswith('\\\\?\\UNC\\'):
        return '\\\\' + value[8:]
    if value.startswith('\\\\?\\'):
        return value[4:]
    return value


def default_profile():
    """Keep the existing Windows profile and follow XDG on Linux."""
    from pathlib import Path
    if os.name == 'nt':
        return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'MusicCatalogManager'
    data = os.environ.get('XDG_DATA_HOME', '')
    base = Path(data) if data and Path(data).is_absolute() else Path.home() / '.local' / 'share'
    return base / 'music-catalog-manager'
