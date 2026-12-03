"""Build and smoke-test a Linux bundle using the current Python environment."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kwargs):
    subprocess.run([str(a) for a in args], cwd=ROOT, check=True, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deb', action='store_true', help='Also build a Debian/Ubuntu package (requires dpkg-deb)')
    args = parser.parse_args()
    if sys.platform != 'linux':
        parser.error('Build the Linux application on Linux.')
    if args.deb and not shutil.which('dpkg-deb'):
        parser.error('dpkg-deb is required for --deb')
    version = json.loads((ROOT / 'src/music_catalog_manager/resources/release.json').read_text())['version']
    arch = platform.machine()
    output = ROOT / 'dist/linux'
    output.mkdir(parents=True, exist_ok=True)
    run(sys.executable, ROOT / 'scripts/release.py', '--check')
    run(sys.executable, ROOT / 'scripts/release.py', '--stamp')
    licenses = ROOT / 'build/linux-licenses'
    shutil.copytree(ROOT / 'third_party_licenses', licenses, dirs_exist_ok=True)
    run(sys.executable, ROOT / 'scripts/collect_licenses.py', '--output', licenses)
    run(sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
        '--distpath', output, '--workpath', ROOT / 'build/linux', ROOT / 'MusicCatalogManager.spec',
        env={**os.environ, 'MCM_LICENSE_DIR': str(licenses)})
    bundle = output / 'MusicCatalogManager'
    # Verify the actual frozen program with an isolated, disposable profile.
    with tempfile.TemporaryDirectory(prefix='mcm-linux-smoke-') as profile:
        run(bundle / 'MusicCatalogManager', '--smoke-test', '--profile', profile,
            env={**os.environ, 'QT_QPA_PLATFORM': 'offscreen'}, timeout=90)
        result = json.loads((Path(profile) / 'smoke-result.json').read_text())
        required = ('window_visible', 'playback_controls', 'icon_loaded', 'playlist_grouping',
                    'cover_search', 'catalog_cleanup', 'smart_playlists', 'portable_collection')
        if result['version'] != version or not all(result.get(key) for key in required):
            raise RuntimeError(f'Packaged application smoke test failed: {result}')
        (output / 'smoke-result.json').write_text(json.dumps(result, indent=2))
    archive = output / f'MusicCatalogManager-{version}-linux-{arch}.tar.gz'
    with tarfile.open(archive, 'w:gz') as tar:
        tar.add(bundle, arcname=bundle.name)
    artifacts = [archive]
    if args.deb:
        deb_arch = subprocess.check_output(['dpkg', '--print-architecture'], text=True).strip()
        with tempfile.TemporaryDirectory(prefix='mcm-deb-') as stage:
            stage = Path(stage)
            shutil.copytree(bundle, stage / 'opt/music-catalog-manager')
            applications = stage / 'usr/share/applications'
            applications.mkdir(parents=True)
            shutil.copy2(ROOT / 'packaging/linux/music-catalog-manager.desktop', applications)
            icons = stage / 'usr/share/icons/hicolor/256x256/apps'
            icons.mkdir(parents=True)
            shutil.copy2(ROOT / 'src/music_catalog_manager/resources/icon.png', icons / 'music-catalog-manager.png')
            bin_dir = stage / 'usr/bin'
            bin_dir.mkdir(parents=True)
            (bin_dir / 'music-catalog-manager').symlink_to('/opt/music-catalog-manager/MusicCatalogManager')
            control = stage / 'DEBIAN'
            control.mkdir()
            (control / 'control').write_text(
                f'Package: music-catalog-manager\nVersion: {version}\nArchitecture: {deb_arch}\n'
                'Maintainer: Music Catalog Manager contributors\nSection: sound\nPriority: optional\n'
                'Depends: libc6 (>= 2.39), libgl1, libegl1, libxkbcommon0, libdbus-1-3, '
                'libxcb1, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, '
                'libxcb-render-util0, libxcb-xinerama0, libxcb-xkb1, libxkbcommon-x11-0, '
                'libasound2t64 | libasound2, libpulse0\n'
                'Description: Local music catalog and player\n'
                ' Offline music library with tag editing, playlists, artwork and backups.\n')
            package = output / f'music-catalog-manager_{version}_{deb_arch}.deb'
            run('dpkg-deb', '--root-owner-group', '--build', stage, package)
            artifacts.append(package)
    checksums = []
    for artifact in artifacts:
        with artifact.open('rb') as stream:
            checksums.append(f'{hashlib.file_digest(stream, "sha256").hexdigest()}  {artifact.name}\n')
    (output / 'SHA256SUMS').write_text(''.join(checksums))
    for artifact in artifacts:
        print(artifact)


if __name__ == '__main__':
    main()
