"""Synthetic coverage for the portable launch path. No game data required."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import sys

from PIL import Image
from portable import play


class PortableTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name).resolve() / '한글 경로'
        self.home = self.game / 'DRTC-KO'
        self.home.mkdir(parents=True)
        self.exe = self.game / 'prog.exe'
        self.exe.write_bytes(b'fixture')
        home = patch.object(play, 'HOME', self.home)
        home.start()
        self.addCleanup(home.stop)

    def test_refuse_modified_or_installed(self):
        with self.assertRaisesRegex(ValueError, 'Steam'):
            play.check_game(self.game)
        (self.game / play.common.STATE_FILE).touch()
        with self.assertRaisesRegex(ValueError, '기존'):
            play.check_game(self.game)

    def test_build_resources_and_preserve_original(self):
        rel = 'deathforth/test.df'
        source = self.game / rel
        source.parent.mkdir()
        original = b'"Greeting" print\n'
        source.write_bytes(original)
        (self.home / 'data').mkdir()
        summary = {'game_build': '26825145', 'source_sha256': {rel: play.common.sha(original)}}
        (self.home / 'data/expected_source.json').write_text(json.dumps(summary), 'utf-8')
        (self.home / 'english.json').write_text('{"string_literal":{"en":{}}}', 'utf-8')
        po = self.home / 'translations'
        po.mkdir()
        for name in [f'{i:03}' for i in range(1, 35)] + ['native-ko', 'character-names']:
            (po / (name + '.po')).write_text('msgid ""\nmsgstr ""\n', 'utf-8')
        (po / '001.po').write_text('msgctxt "deathforth/test.df"\nmsgid "Greeting"\nmsgstr "안녕"\n', 'utf-8')
        Image.new('RGBA', (3072, 3072), 'white').save(self.home / 'atlas.png')
        (self.home / 'padded.png').touch()
        out = self.home / 'run-fixture'
        paths = play.prepare(self.game, out)
        self.assertIn(rel, paths)
        self.assertIn('안녕', (out / 'assets/dr2c' / rel).read_text('utf-8'))
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(self.exe.read_bytes(), b'fixture')

    def test_launch_owns_only_its_new_process_and_cleans_up(self):
        (self.home / 'renderer.js').write_text('// test', 'utf-8')
        api = Mock()
        device = api.get_local_device.return_value
        device.spawn.return_value = 17
        session = device.attach.return_value
        start = session.create_script.return_value.exports_sync.start
        device.resume.side_effect = lambda _: session.on.call_args.args[1]('process-terminated')
        with patch.dict(sys.modules, frida=api), patch.object(play, 'prepare', return_value=[]), \
             patch.object(play.common, 'ORIGINAL_EXE', play.common.sha(b'fixture')), \
             patch.object(play.common, 'assert_not_running'):
            start.return_value = 'ko'
            play.play()
            device.spawn.assert_called_once_with(str(self.exe), cwd=str(self.game))
            device.attach.assert_called_once_with(17)
            device.resume.assert_called_once_with(17)
            device.kill.assert_not_called()
            start.side_effect = RuntimeError('render error')
            with self.assertRaisesRegex(RuntimeError, 'render error'):
                play.play()
            device.kill.assert_called_once_with(17)
            device.resume.assert_called_once_with(17)
            self.assertFalse(list(self.home.glob('run-*')))
