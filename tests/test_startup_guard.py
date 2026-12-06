import hashlib
from pathlib import Path
import tempfile
import unittest

from tools.startup_guard import LOADER_ENTRY, STARTUP_SCRIPTS, guard_loader_bundle, guard_payload


SEPARATOR = '\n✄\n'.encode('utf-8')
INDEX = '// Loader test fixture\nexport default require_index();\n'.encode('utf-8')
SOURCE_MAP = b'{"version":3}'
BUNDLE = SEPARATOR.join((f'📦\n{len(INDEX)} /index.js\n{len(SOURCE_MAP)} /index.js.map'.encode(), INDEX, SOURCE_MAP))


class StartupGuardTests(unittest.TestCase):
    def test_guard_preserves_the_bundle_and_uses_utf8_byte_lengths(self):
        result = guard_loader_bundle(BUNDLE, '26825145', 'exe-hash', {'deathforth/base.df': 'source-hash'})
        header, index, source_map = result.split(SEPARATOR, 2)
        self.assertIn(f'{len(index)} /index.js'.encode(), header)
        self.assertEqual(source_map, SOURCE_MAP)
        self.assertTrue(index.startswith(b'// Loader test fixture\n'))
        self.assertIn(b'drtcKoAllowOverlay("26825145", "exe-hash", {"deathforth/base.df":"source-hash"})', index)
        self.assertIn(b'rpc.exports.init = function () {', index)
        self.assertTrue(index.endswith(b')) { require_index(); drtcKoWindowsUi(); }\n};\nexport default undefined;\n'))
        self.assertIn(b'function drtcKoWindowsUi()', index)

    def test_native_linux_bundle_does_not_run_windows_hooks(self):
        _, index, _ = guard_loader_bundle(BUNDLE, '26825145', 'exe-hash', {}, windows=False).split(SEPARATOR, 2)
        self.assertIn(b'{ require_index(); }', index)
        self.assertNotIn(b'drtcKoWindowsUi', index)

    def test_unknown_bundle_structure_is_rejected(self):
        for bundle in (b'arbitrary JavaScript', BUNDLE.replace(b'require_index', b'require_other')):
            with self.subTest(bundle=bundle), self.assertRaisesRegex(ValueError, 'Unexpected loader bundle'):
                guard_loader_bundle(bundle, '26825145', 'exe-hash', {})

    def test_install_records_the_hash_of_the_guarded_loader(self):
        relative = 'loader/' + LOADER_ENTRY
        with tempfile.TemporaryDirectory() as folder:
            payload = Path(folder)
            path = payload / relative
            path.parent.mkdir(parents=True)
            path.write_bytes(BUNDLE)
            old_hash = hashlib.sha256(BUNDLE).hexdigest()
            entry = {'source': relative, 'target': LOADER_ENTRY, 'sha256': old_hash}
            manifest = {'game_build': '26825145', 'patched_exe_sha256': 'exe-hash',
                        'source_sha256': dict.fromkeys(STARTUP_SCRIPTS, 'source-hash'), 'files': [entry]}
            guard_payload(payload, manifest)
            self.assertEqual(entry['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertNotEqual(entry['sha256'], old_hash)
            self.assertIn(b'"deathforth/events/common/UVULA.df":"source-hash"', path.read_bytes())
