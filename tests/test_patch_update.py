"""Update regressions with synthetic Windows/Proton and native Linux installs."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import installer_common as common
from tools import patch_update, release_install


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.game = self.base/'게임 폴더'
        self.game.mkdir()
        self.original_backup = self.base/'first backup'
        self.update_backup = self.base/'update backup'
        self.loader = self.base/'1.MOD LOADER'
        self.loader.mkdir()
        self.original_exe = b'original executable fixture'
        self.patched_exe = b'patched executable fixture'
        self.sources = {'deathforth/start.df': common.sha(b'original script')}
        (self.game/'deathforth').mkdir()
        (self.game/'deathforth/start.df').write_bytes(b'original script')
        (self.game/'mods').mkdir()
        (self.game/'mods/shared.txt').write_bytes(b'user mod before patch')
        mocks = contextlib.ExitStack()
        self.addCleanup(mocks.close)
        for name, value in (
            ('ORIGINAL_EXE', common.sha(self.original_exe)),
            ('PATCHED_EXE', common.sha(self.patched_exe)),
            ('LINUX_EXE_SHA256', common.sha(b'native executable fixture')),
        ):
            mocks.enter_context(patch.object(common, name, value))
        mocks.enter_context(patch.object(common, 'source_builds', return_value={'test-build': self.sources}))
        mocks.enter_context(patch.object(common, 'assert_not_running'))

    def payload(self, folder, native, new=False):
        gadget = 'dr2c-gadget.so' if native else 'dr2c-gadget.dll'
        files = {
            'loader/'+gadget: b'gadget',
            'loader/dr2c-gadget.config': b'config',
            'loader/mods/dr2c-mod-loader/index.js': b'loader',
            'DRTC_KO/package.json': b'new package' if new else b'old package',
        }
        if new:
            files.update({'DRTC_KO/new/sub/file.txt': b'new Korean file',
                          'loader/mods/user-added.txt': b'overlay from new patch'})
        else:
            files.update({'DRTC_KO/obsolete/old.txt': b'old Korean file',
                          'loader/mods/shared.txt': b'overlay from old patch'})
        entries = []
        for rel, data in files.items():
            path = folder/rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            target = rel.removeprefix('loader/') if rel.startswith('loader/') else 'mods/'+rel
            entries.append({'source': rel, 'target': target, 'sha256': common.sha(data)})
        manifest = {
            'schema': 1, 'game_build': 'test-build',
            'original_exe_sha256': common.LINUX_EXE_SHA256 if native else common.ORIGINAL_EXE,
            'patched_exe_sha256': None if native else common.sha(self.patched_exe),
            'source_sha256': self.sources, 'files': entries,
        }
        (folder/'manifest.json').write_bytes(common.json_bytes(manifest))

    def install(self, native=False):
        self.exe = self.game/(common.LINUX_EXE if native else 'prog.exe')
        if native:
            self.original_exe = b'native executable fixture'
        self.exe.write_bytes(self.original_exe)
        payload = self.base/'old payload'
        self.payload(payload, native)
        with patch.object(common, 'patch_bytes', return_value=self.patched_exe):
            common.install(self.game, payload, self.original_backup, apply=True)
        # Existing schema-1 backups have no update-specific fields.
        self.old_backup = common.tree(self.original_backup)
        (self.game/'mods/DRTC_KO/obsolete/user-note.txt').write_bytes(b'keep me')
        (self.game/'mods/user-added.txt').write_bytes(b'user mod after patch')
        self.new_payload = self.base/'new payload'
        self.payload(self.new_payload, native, new=True)

    def update(self, apply=True):
        return patch_update.update(self.game, self.new_payload, self.update_backup, apply=apply)

    def check_update_and_uninstall(self, native):
        self.install(native)
        before = common.tree(self.game)
        check = self.update(apply=False)
        self.assertEqual((check['changed_files'], check['added_files'], check['removed_files']), (3, 1, 1))
        self.assertEqual(common.tree(self.game), before)
        self.assertFalse(self.update_backup.exists())
        exe_before = (self.exe.read_bytes(), self.exe.stat().st_mtime_ns)
        result = self.update()
        self.assertEqual(result['status'], 'updated')
        self.assertEqual(exe_before, (self.exe.read_bytes(), self.exe.stat().st_mtime_ns))
        self.assertFalse((self.game/'mods/DRTC_KO/obsolete/old.txt').exists())
        self.assertEqual((self.game/'mods/shared.txt').read_bytes(), b'user mod before patch')
        self.assertEqual((self.game/'mods/DRTC_KO/new/sub/file.txt').read_bytes(), b'new Korean file')
        self.assertFalse((self.game/common.UPDATE_FILE).exists())
        self.assertFalse((self.game/common.LOCK_FILE).exists())
        common.uninstall(self.game, apply=True)
        self.assertEqual(self.exe.read_bytes(), self.original_exe)
        self.assertEqual((self.game/'mods/user-added.txt').read_bytes(), b'user mod after patch')
        self.assertEqual((self.game/'mods/DRTC_KO/obsolete/user-note.txt').read_bytes(), b'keep me')
        self.assertFalse((self.game/'mods/DRTC_KO/new').exists())
        self.assertEqual(common.tree(self.original_backup), self.old_backup)

    def test_windows_or_proton_update_and_uninstall(self):
        self.check_update_and_uninstall(native=False)

    def test_native_linux_update_and_uninstall(self):
        self.check_update_and_uninstall(native=True)

    def test_ctrl_c_after_state_replace_rolls_back(self):
        self.install()
        before = common.tree(self.game)
        write = common.atomic_write
        interrupted = False

        def interrupt(path, data, **kwargs):
            nonlocal interrupted
            write(path, data, **kwargs)
            if path == self.game/common.STATE_FILE and not interrupted:
                interrupted = True
                raise KeyboardInterrupt('after state replacement')

        with patch.object(common, 'atomic_write', side_effect=interrupt):
            with self.assertRaisesRegex(ValueError, 'Rolled back'):
                self.update()
        self.assertEqual(common.tree(self.game), before)
        self.assertEqual(common.tree(self.original_backup), self.old_backup)
        common.uninstall(self.game, apply=True)

    def test_retry_finishes_incomplete_rollback(self):
        self.install(native=True)
        before = common.tree(self.game)
        write = common.atomic_write
        calls = 0

        def lock(path, data, **kwargs):
            nonlocal calls
            if path == self.game/'mods/DRTC_KO/package.json':
                calls += 1
                if calls == 1:
                    write(path, data, **kwargs)
                raise PermissionError('locked file fixture')
            write(path, data, **kwargs)

        with patch.object(common, 'atomic_write', side_effect=lock):
            with self.assertRaisesRegex(ValueError, 'Rollback incomplete'):
                self.update()
        with self.assertRaisesRegex(ValueError, 'Update recovery is pending'):
            common.uninstall(self.game, apply=True)
        self.assertEqual(self.update(apply=False)['status'], 'recovery-pending')
        self.assertEqual(self.update()['status'], 'rolled-back')
        self.assertEqual(common.tree(self.game), before)
        self.assertEqual(common.tree(self.original_backup), self.old_backup)
        self.update_backup = self.base/'retry backup'
        self.assertEqual(self.update()['status'], 'updated')

    def test_refuses_altered_installed_file(self):
        self.install()
        (self.game/'mods/DRTC_KO/package.json').write_bytes(b'local edit')
        before = common.tree(self.game)
        with self.assertRaisesRegex(ValueError, 'Installed file was modified'):
            self.update()
        self.assertEqual(common.tree(self.game), before)
        self.assertFalse(self.update_backup.exists())

    def test_refuses_altered_original_backup(self):
        self.install()
        (self.original_backup/'original/prog.exe').write_bytes(b'corrupt backup')
        before = common.tree(self.game)
        with self.assertRaisesRegex(ValueError, 'Full original backup hash'):
            self.update()
        self.assertEqual(common.tree(self.game), before)
        self.assertFalse(self.update_backup.exists())

    def test_refuses_altered_payload(self):
        self.install()
        (self.new_payload/'DRTC_KO/package.json').write_bytes(b'corrupt payload')
        before = common.tree(self.game)
        with self.assertRaisesRegex(ValueError, 'Payload file SHA-256 mismatch'):
            self.update()
        self.assertEqual(common.tree(self.game), before)
        self.assertFalse(self.update_backup.exists())

    def test_refuses_overlapping_backup_and_concurrent_operation(self):
        self.install()
        self.update_backup = self.original_backup/'nested'
        with self.assertRaisesRegex(ValueError, 'backup folders must not overlap'):
            self.update()
        self.assertEqual(common.tree(self.original_backup), self.old_backup)
        common.acquire_lock(self.game, 'other-operation')
        with self.assertRaises(FileExistsError):
            self.update()
        self.assertEqual((self.game/common.LOCK_FILE).read_text(), 'other-operation')

    def test_second_update_preserves_older_backups(self):
        self.install()
        self.update()
        prior = self.update_backup
        prior_snapshot = common.tree(prior)
        self.update_backup = self.original_backup/'nested'
        with self.assertRaisesRegex(ValueError, 'backup folders must not overlap'):
            self.update()
        self.update_backup = self.base/'third backup'
        self.assertEqual(self.update()['status'], 'updated')
        common.uninstall(self.game, apply=True)
        self.assertEqual(self.exe.read_bytes(), self.original_exe)
        self.assertEqual(common.tree(self.original_backup), self.old_backup)
        self.assertEqual(common.tree(prior), prior_snapshot)

    def test_installer_cli_dispatches_update_with_check_and_apply(self):
        self.install()
        build_report = dict.fromkeys((
            'source_df_hashes_verified', 'translated_script_entries', 'replaced_literal_occurrences',
            'generated_df_files', 'native_po_entries_applied', 'empty_sentinel_entries',
            'random_name_rows_applied', 'random_name_tables_skipped',
        ), 0)

        def prepare(game, loader, payload, gadget):
            self.assertEqual(game, self.game)
            self.assertEqual(loader, self.loader)
            self.payload(payload, native=False, new=True)
            return build_report

        arguments = ['install.py', '--update', '--game-root', str(self.game),
                     '--loader-root', str(self.loader), '--backup-root', str(self.update_backup)]
        with patch.object(release_install, 'verified_loader', return_value=(self.loader, {})), \
             patch.object(release_install, 'prepare_payload', side_effect=prepare):
            for mode in ('--check', '--apply'):
                out = io.StringIO()
                with patch('sys.argv', [*arguments, mode]), contextlib.redirect_stdout(out):
                    self.assertEqual(release_install.main(), 0)
                result = json.loads(out.getvalue())
                self.assertEqual(result['mode'], 'update')
                self.assertEqual(result['apply'], mode == '--apply')
