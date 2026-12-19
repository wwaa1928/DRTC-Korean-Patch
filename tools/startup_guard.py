"""Add a local compatibility check before the verified Frida loader starts."""

import hashlib
import json
from pathlib import Path

from .windows_ime import adapt_ime


LOADER_ENTRY = 'mods/dr2c-mod-loader/main.js'
STARTUP_SCRIPTS = (
    'deathforth/base.df',
    'deathforth/boot.df',
    'deathforth/events/common/UVULA.df',
    'deathforth/weaponfilt.df',
    'deathforth/weapondef/Sycamore_workbench.df',
)
_PACKAGE_HEADER = '📦\n'.encode('utf-8')
_SECTION_SEPARATOR = '\n✄\n'.encode('utf-8')
_BOOT = b'export default require_index();\n'


def guard_payload(payload, manifest):
    executable_hash = manifest['patched_exe_sha256']
    if executable_hash is None:
        executable_hash = manifest['original_exe_sha256']

    entry = next(item for item in manifest['files'] if item['target'] == LOADER_ENTRY)
    path = payload / entry['source']
    sources = {name: manifest['source_sha256'][name] for name in STARTUP_SCRIPTS}
    bundle = guard_loader_bundle(path.read_bytes(), manifest['game_build'], executable_hash, sources,
                                 windows=manifest['patched_exe_sha256'] is not None)
    path.write_bytes(bundle)
    entry['sha256'] = hashlib.sha256(bundle).hexdigest()

    if manifest['patched_exe_sha256'] is not None:
        for item in manifest['files']:
            if item['target'] == 'mods/dr2c-mod-loader/index.js':
                script = payload / item['source']
                patched = adapt_ime(script.read_text(encoding='utf-8')).encode('utf-8')
                script.write_bytes(patched)
                item['sha256'] = hashlib.sha256(patched).hexdigest()


def guard_loader_bundle(bundle, game_build, executable_hash, source_hashes, *, windows=True):
    """Wrap the single entry module without changing the supplied loader code."""
    sections = bundle.split(_SECTION_SEPARATOR, 2)
    if len(sections) != 3:
        raise ValueError('Unexpected loader bundle format.')
    header, index, source_map = sections
    if header != _header(index, source_map) or not index.endswith(_BOOT):
        raise ValueError('Unexpected loader bundle entry point.')

    guard = Path(__file__).with_suffix('.js').read_bytes()
    args = ', '.join(json.dumps(value, separators=(',', ':'))
                     for value in (game_build, executable_hash, source_hashes))
    windows_ui = windows and game_build in {'26825145', '26930053'}
    if windows_ui:
        guard += b'\n' + Path(__file__).with_name('windows_ui.js').read_bytes()
    after_load = ' drtcKoWindowsUi();' if windows_ui else ''
    boot = (
        'rpc.exports.init = function () {\n'
        f'    if (drtcKoAllowOverlay({args})) {{ require_index();{after_load} }}\n'
        '};\n'
        'export default undefined;\n'
    )
    guarded_index = index[:-len(_BOOT)] + guard + b'\n' + boot.encode('utf-8')
    return _SECTION_SEPARATOR.join((_header(guarded_index, source_map), guarded_index, source_map))


def _header(index, source_map):
    sizes = f'{len(index)} /index.js\n{len(source_map)} /index.js.map'
    return _PACKAGE_HEADER + sizes.encode('ascii')
