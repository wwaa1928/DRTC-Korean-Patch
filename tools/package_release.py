"""Build the downloadable patch ZIP from the checked-out Git revision."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent.parent
PACKAGE_PATHS = (
    'Make-Copy-Windows.pyw', 'Install-Windows.cmd', 'README.md', 'THIRD_PARTY_NOTICES.md', 'build_ko.py',
    'data', 'docs/screenshots', 'fonts', 'install.py', 'licenses', 'make_hangul_atlas.py', 'package.json',
    'requirements.txt', 'tools', 'translations', 'uninstall.py', 'vendor',
)
REQUIRED_FILES = (
    'Make-Copy-Windows.pyw', 'Install-Windows.cmd', 'install.py', 'tools/windows_installer.py', 'requirements.txt',
    'docs/screenshots/windows-game-folder.png', 'docs/screenshots/windows-loader-folder.png',
    'docs/screenshots/windows-install-confirm.png',
    'docs/screenshots/windows-patch-actions.png',
)


def package_release(output, tag=None):
    version = json.loads((ROOT / 'package.json').read_text(encoding='utf-8'))['version']
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:[-+][a-zA-Z0-9]+(?:[.-][a-zA-Z0-9]+)*)?', version):
        raise ValueError(f'Invalid package version: {version}')
    if tag is not None and tag != f'v{version}':
        raise ValueError(f'Release tag {tag} does not match package version {version}.')
    name = f'DRTC-Korean-Patch-v{version}'
    archive = output.resolve() / f'{name}.zip'
    archive.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ['git', 'archive', '--format=zip', f'--prefix={name}/', f'--output={archive}', 'HEAD', '--', *PACKAGE_PATHS],
        cwd=ROOT, check=True,
    )
    with ZipFile(archive) as zipped:
        bad_file = zipped.testzip()
        if bad_file:
            raise ValueError(f'ZIP verification failed: {bad_file}')
        for required in REQUIRED_FILES:
            zipped.getinfo(f'{name}/{required}')
    return archive


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tag')
    args = parser.parse_args()
    print(package_release(args.output, args.tag))
