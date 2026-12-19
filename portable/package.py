"""Build the Windows portable preview from pinned dependencies, outside the game."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build_ko

RUNTIME = {
    'python.zip': '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3',
    'frida-17.19.0-cp37-abi3-win_amd64.whl': 'e920c1f6529364c5701d3be8b33e913972c2863dcc2f9e48dcc86efafe286bdb',
    'pillow-11.3.0-cp312-cp312-win_amd64.whl': 'a6444696fce635783440b7f7a9fc24b3ad10a9ea3f0ab66c5905be1c19ccf17d',
    'polib-1.2.0-py2.py3-none-any.whl': '1c77ee1b81feb31df9bca258cbc58db1bbb32d10214b173882452c73af06d62d',
}


def verify(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f'Unexpected dependency: {path}')
    return path


def renderer(upstream):
    # Only extract the pinned rendering, string and Windows symbol routines.
    # Exclude upstream main(), script discovery, mod UI and archive installer.
    path = verify(upstream / 'index.js', '7e9083c339b012a10b06764f239bb1f372a2fcb1c553340d640c0579ec1b9801')
    lines = path.read_text('utf-8').split('\n')

    def part(start, end):
        return '\n'.join(lines[start - 1:end])

    ui = (ROOT / 'tools/windows_ui.js').read_text('utf-8')
    ui = ui[:ui.index('    const { base')] + '    const base = Process.mainModule.base;\n    const labels = LANG;\n' + ui[ui.index('    const inKorean'):]
    return '\n'.join([
        '// Windows text routines adapted from sevenshape (ISC, see licenses).',
        (ROOT / 'portable/korean.js').read_text('utf-8'),
        part(45, 246), part(430, 434), part(1014, 2720), part(6834, 8952),
        part(9447, 9613), part(9711, 9750), part(9798, 9799), part(10378, 10403),
        'function initializeWindowsSymbols() {', part(949, 964), part(793, 801),
        part(815, 820), '}', ui,
    ])


def pad(atlas, path):
    # Repeat each edge pixel into a one-pixel gutter without blending cells.
    with Image.open(atlas) as src:
        if src.size != (3072, 3072):
            raise ValueError('Unexpected font dimensions')
        rows = Image.new('RGBA', (3584, 3072))
        result = Image.new('RGBA', (3584, 3584))
        for i in range(256):
            x = i * 12
            for left, right, offset in [(0, 1, 0), (0, 12, 1), (11, 12, 13)]:
                rows.paste(src.crop((x+left, 0, x+right, 3072)), (14*i+offset, 0))
        for i in range(256):
            y = i * 12
            for top, bottom, offset in [(0, 1, 0), (0, 12, 1), (11, 12, 13)]:
                result.paste(rows.crop((0, y+top, 3584, y+bottom)), (0, 14*i+offset))
        result.save(path)


def package(upstream, wheels, output):
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / 'DRTC-KO'
        runtime = dest / 'runtime'
        for name, digest in RUNTIME.items():
            with ZipFile(verify(wheels / name, digest)) as archive:
                archive.extractall(runtime)
        (runtime / 'python312._pth').write_text('python312.zip\n.\n..\n', 'ascii')
        for rel in ('build_ko.py', 'package.json', 'tools/__init__.py', 'tools/installer_common.py',
                    'tools/source_lexer.py', 'data/expected_source.json', 'data/protected_strings.json',
                    'licenses/Galmuri-OFL.txt', 'README.md'):
            (dest / rel).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / rel, dest / rel)
        for folder in ('translations', 'vendor'):
            paths = subprocess.check_output(['git', 'ls-files', folder], cwd=ROOT, text=True)
            for rel in paths.splitlines():
                (dest / rel).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(ROOT / rel, dest / rel)
        shutil.copyfile(ROOT / 'portable/play.py', dest / 'play.py')
        assets = upstream / 'assets'
        shutil.copyfile(upstream / 'LICENSE', dest / 'licenses/sevenshape-ISC.txt')
        shutil.copyfile(assets / 'font_ucs2_12x12.png.LICENSE', dest / 'licenses/Fusion-Pixel.txt')
        font = verify(assets / 'font_ucs2_12x12.png', 'a9cef22a4823b2f679d6ab2164f3c90270243e8fec64c60e1323b34e361c9277')
        build_ko.merge_hangul(font, dest / 'atlas.png')
        pad(dest / 'atlas.png', dest / 'padded.png')
        lang = verify(assets / 'lang.json', '0f6bfa059ee011e6f1d8a15fba28cabb1a7b17ba5f6aedc01be72c73e51911e0')
        english = json.loads(lang.read_text('utf-8'))['string_literal']['en']
        (dest / 'english.json').write_text(json.dumps({'string_literal': {'en': english}}), 'utf-8')
        js = dest / 'renderer.js'
        js.write_text(renderer(upstream), 'utf-8')
        subprocess.run(['node', '--check', str(js)], check=True)
        with ZipFile(output, 'w', compression=ZIP_DEFLATED, compresslevel=5) as archive:
            for file in sorted(dest.rglob('*')):
                if file.is_file():
                    archive.write(file, file.relative_to(temp))
            archive.write(ROOT / 'portable/start.cmd', '한국어로 실행.cmd')
            archive.write(ROOT / 'portable/README.md', '먼저 읽어주세요.txt')
        with ZipFile(output) as archive:
            if archive.testzip():
                raise ValueError('ZIP integrity error')


if __name__ == '__main__':
    package(*map(Path, sys.argv[1:]))
