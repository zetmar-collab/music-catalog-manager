import os
from pathlib import Path

import pytest

from music_catalog_manager.paths import default_profile
from music_catalog_manager.services.rename import safe_name


@pytest.mark.skipif(os.name == 'nt', reason='XDG applies to the Linux profile')
def test_xdg_profile(monkeypatch, tmp_path):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'windows'))
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'data with spaces'))
    assert default_profile() == tmp_path / 'data with spaces/music-catalog-manager'
    monkeypatch.setenv('XDG_DATA_HOME', 'relative/ignored')
    assert default_profile() == Path.home() / '.local/share/music-catalog-manager'
    monkeypatch.delenv('XDG_DATA_HOME')
    assert default_profile() == Path.home() / '.local/share/music-catalog-manager'


@pytest.mark.skipif(os.name == 'nt', reason='Linux filename byte limit')
def test_unicode_filename_fits_filesystem(tmp_path):
    name = safe_name('音楽🎵' * 100, '.flac')
    assert len(name.encode('utf-8')) <= 240
    assert name.endswith('.flac')
    (tmp_path / name).write_bytes(b'')


@pytest.mark.skipif(os.name == 'nt', reason='Linux case-sensitive paths')
def test_scanner_keeps_case_distinct_files(store, tmp_path, audio_factory):
    from music_catalog_manager.services.scanner import scan
    root = tmp_path / 'Music'
    audio_factory(root / 'Song.wav')
    audio_factory(root / 'song.wav')
    scan(store, store.add_root(root))
    assert {Path(row['path']).name for row in store.tracks()} == {'Song.wav', 'song.wav'}
