"""Update regressions with synthetic Windows/Proton and native Linux installs."""
import contextlib
import datetime
import io
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import installer_common as common
from tools import patch_update, release_install


STEAM_BUILD = '26825145'


def exit_after_replacing_file(game, payload, backup, sources, ready, exit_now, replacements=1):
    replace = patch_update.replace_file
    calls = 0

    def replace_and_exit(*args, **kwargs):
        nonlocal calls
        replace(*args, **kwargs)
        calls += 1
        if calls == replacements:
            ready.set()
            os._exit(75 if exit_now.wait(25) else 76)

    with patch.object(common, 'LINUX_EXE_SHA256', common.file_sha(game/common.LINUX_EXE)), \
         patch.object(common, 'source_builds', return_value={STEAM_BUILD: sources}), \
         patch.object(common, 'assert_not_running'), \
         patch.object(patch_update, 'replace_file', side_effect=replace_and_exit):
        patch_update.update(game, payload, backup, apply=True)


def exit_during_backup(game, payload, backup, sources, updating, phase, backup_parent):
    copy_file = common.shutil.copy2
    atomic_write = common.atomic_write

    def copy_and_exit(source, destination):
        result = copy_file(source, destination)
        if phase == 'copy':
            os._exit(75)
        return result

    def write_or_exit(path, data, **kwargs):
        marker = common.UPDATE_FILE if updating else common.TRANSACTION_FILE
        if phase == 'owner' and path.name == 'owner.json':
            os._exit(75)
        if phase == 'marker' and path == game/marker:
            os._exit(75)
        atomic_write(path, data, **kwargs)

    operation = patch_update.update if updating else common.install
    with patch.object(common, 'LINUX_EXE_SHA256', common.file_sha(game/common.LINUX_EXE)), \
         patch.object(common, 'source_builds', return_value={STEAM_BUILD: sources}), \
         patch.object(common, 'assert_not_running'), \
         patch.object(common.shutil, 'copy2', side_effect=copy_and_exit), \
         patch.object(common, 'atomic_write', side_effect=write_or_exit):
        operation(game, payload, backup, apply=True, backup_parent=backup_parent)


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
        mocks.enter_context(patch.object(common, 'source_builds', return_value={STEAM_BUILD: self.sources}))
        mocks.enter_context(patch.object(common, 'assert_not_running'))

    def payload(self, folder, native, new=False, package=None):
        gadget = 'dr2c-gadget.so' if native else 'dr2c-gadget.dll'
        files = {
            'loader/'+gadget: b'gadget',
            'loader/dr2c-gadget.config': b'config',
            'loader/mods/dr2c-mod-loader/index.js': b'loader',
            'DRTC_KO/package.json': package or (b'new package' if new else b'old package'),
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
            'schema': 1, 'game_build': STEAM_BUILD,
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

    def interrupt_backup(self, payload, backup, updating, phase, *, backup_parent=None):
        before = common.game_inventory(self.game)
        child = multiprocessing.get_context('spawn').Process(
            target=exit_during_backup, args=(self.game, payload, backup, self.sources, updating, phase, backup_parent),
        )
        child.start()
        try:
            child.join(20)
            self.assertEqual(child.exitcode, 75)
        finally:
            if child.is_alive():
                child.terminate()
                child.join(10)
            child.close()
        self.assertEqual(common.game_inventory(self.game), before)
        self.assertEqual(release_install.recover_local(self.game)['status'], 'no-recovery-needed')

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
        before = common.game_inventory(self.game)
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
        self.assertEqual(common.game_inventory(self.game), before)
        self.assertEqual(common.tree(self.original_backup), self.old_backup)
        common.uninstall(self.game, apply=True)

    def test_retry_finishes_incomplete_rollback(self):
        self.install(native=True)
        before = common.game_inventory(self.game)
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
        self.assertEqual(common.game_inventory(self.game), before)
        self.assertEqual(common.tree(self.original_backup), self.old_backup)
        self.update_backup = self.base/'retry backup'
        self.assertEqual(self.update()['status'], 'updated')

    def test_recover_after_process_exits_without_cleanup(self):
        self.install(native=True)
        before = common.game_inventory(self.game)
        context = multiprocessing.get_context('spawn')
        ready, exit_now = context.Event(), context.Event()
        child = context.Process(target=exit_after_replacing_file, args=(
            self.game, self.new_payload, self.update_backup, self.sources, ready, exit_now,
        ))
        child.start()
        try:
            self.assertTrue(ready.wait(20), 'Updater did not reach its first file replacement')
            self.assertTrue((self.game/common.UPDATE_FILE).is_file())
            for apply in (False, True):
                with self.assertRaisesRegex(FileExistsError, 'An operation lock already exists'):
                    release_install.install_local(self.game, self.loader, apply=apply, updating=True)
        finally:
            exit_now.set()
            child.join(10)
            if child.is_alive():
                child.terminate()
                child.join(10)
        self.assertEqual(child.exitcode, 75)
        self.assertTrue((self.game/common.LOCK_FILE).is_file())
        self.assertEqual(release_install.install_local(self.game, self.loader, updating=True)['status'],
                         'recovery-pending')
        self.assertEqual(release_install.recover_local(self.game)['mode'], 'update')
        self.assertTrue((self.game/common.LOCK_FILE).is_file())
        self.assertEqual(release_install.install_local(self.game, self.loader, apply=True, updating=True)['status'],
                         'rolled-back')
        self.assertFalse((self.game/common.LOCK_FILE).exists())
        self.assertEqual(common.game_inventory(self.game), before)
        self.assertEqual(common.tree(self.original_backup), self.old_backup)

    def check_retry_after_backup_copy_is_interrupted(self, updating, automatic=False):
        if updating:
            self.install(native=True)
            operation, payload, backup = patch_update.update, self.new_payload, self.update_backup
        else:
            (self.game/common.LINUX_EXE).write_bytes(b'native executable fixture')
            payload, backup = self.base/'initial payload', self.original_backup
            self.payload(payload, native=True)
            operation = common.install
        if automatic:
            backup = None

        self.interrupt_backup(payload, backup, updating, 'copy')

        workspace, = self.base.glob('.drtc-ko-backup-*')
        if backup is None:
            backup = Path(common.read_json(workspace/'owner.json')['backup_root'])
        selected_backup = None if automatic else backup
        self.assertTrue(workspace.is_dir())
        self.assertFalse(backup.exists())
        other_workspace, other_owner = common.backup_workspace(self.base/'another game', self.base/'other backup')
        other_workspace.mkdir()
        (other_workspace/'owner.json').write_bytes(other_owner)

        def disk_after_cleanup(_):
            self.assertFalse(workspace.exists())
            self.assertTrue(other_workspace.exists())
            return SimpleNamespace(free=2**30)

        with contextlib.ExitStack() as stack:
            if automatic:
                later = datetime.datetime.now() + datetime.timedelta(minutes=1)
                clock = stack.enter_context(patch.object(common.datetime, 'datetime', wraps=datetime.datetime))
                clock.now.return_value = later
            check = operation(self.game, payload, selected_backup)
            self.assertTrue(check['backup_cleanup_pending'])
            self.assertTrue(workspace.exists())
            if automatic:
                self.assertNotEqual(Path(check['backup_root']), backup)
            stack.enter_context(patch.object(common.shutil, 'disk_usage', side_effect=disk_after_cleanup))
            result = operation(self.game, payload, selected_backup, apply=True)
        self.assertEqual(result['status'], 'updated' if updating else 'installed')
        self.assertTrue(Path(result['backup_root']).is_dir())
        self.assertFalse(workspace.exists())
        self.assertTrue(other_workspace.is_dir())
        self.assertEqual(common.uninstall(self.game, apply=True)['status'], 'uninstalled')

    def test_install_retries_interrupted_backup_at_the_same_path(self):
        self.check_retry_after_backup_copy_is_interrupted(updating=False)

    def test_update_retries_interrupted_backup_at_the_same_path(self):
        self.check_retry_after_backup_copy_is_interrupted(updating=True)

    def test_update_retry_cleans_an_abandoned_automatic_backup(self):
        self.check_retry_after_backup_copy_is_interrupted(updating=True, automatic=True)

    def test_install_retry_cleans_an_abandoned_automatic_backup(self):
        self.check_retry_after_backup_copy_is_interrupted(updating=False, automatic=True)

    def native_install_payload(self):
        (self.game/common.LINUX_EXE).write_bytes(b'native executable fixture')
        payload = self.base/'initial payload'
        self.payload(payload, native=True)
        return payload

    def test_install_retries_when_interrupted_before_writing_the_workspace_owner(self):
        payload = self.native_install_payload()
        self.interrupt_backup(payload, self.original_backup, False, 'owner')
        workspace, _ = common.backup_workspace(self.game, self.original_backup)
        self.assertFalse(workspace.exists())
        self.assertEqual(common.install(self.game, payload, self.original_backup, apply=True)['status'], 'installed')

    def test_install_reuses_verified_backup_after_publication_is_interrupted(self):
        payload = self.native_install_payload()
        args = self.game, payload, self.original_backup
        self.interrupt_backup(payload, self.original_backup, False, 'marker')
        original = self.original_backup/'original'/common.LINUX_EXE
        original_data = original.read_bytes()
        original.write_bytes(b'changed original')
        with self.assertRaisesRegex(ValueError, 'Prepared backup differs'):
            common.install(*args, apply=True)
        self.assertEqual(original.read_bytes(), b'changed original')
        original.write_bytes(original_data)
        before = common.tree(self.original_backup)
        self.assertTrue(common.install(*args)['backup_reused'])
        self.assertEqual(common.tree(self.original_backup), before)
        with patch.object(common, 'copy_backup') as copy:
            result = common.install(*args, apply=True)
        copy.assert_not_called()
        self.assertEqual(result['status'], 'installed')
        self.assertFalse((self.original_backup/common.BACKUP_READY).exists())
        self.assertEqual(common.uninstall(self.game, apply=True)['status'], 'uninstalled')

    def test_update_reuses_verified_automatic_backup_after_publication_is_interrupted(self):
        self.install(native=True)
        self.interrupt_backup(self.new_payload, None, True, 'marker')
        prefix = self.game.name + '_KO_update_backup_'
        backup, = (p for p in self.base.iterdir() if p.name.startswith(prefix))
        before = common.tree(backup)
        check = patch_update.update(self.game, self.new_payload)
        self.assertTrue(check['backup_reused'])
        self.assertEqual(Path(check['backup_root']), backup)
        self.assertEqual(common.tree(backup), before)
        with patch.object(common, 'copy_backup') as copy:
            result = patch_update.update(self.game, self.new_payload, apply=True)
        copy.assert_not_called()
        self.assertEqual(result['status'], 'updated')
        self.assertFalse((backup/common.BACKUP_READY).exists())
        self.assertEqual(common.uninstall(self.game, apply=True)['status'], 'uninstalled')

    def test_update_reuses_the_prepared_backup_in_a_selected_parent(self):
        self.install(native=True)
        parent = self.base/'다른 백업 드라이브'
        parent.mkdir()
        self.interrupt_backup(self.new_payload, None, True, 'marker', backup_parent=parent)
        backup, = parent.iterdir()
        check = patch_update.update(self.game, self.new_payload, backup_parent=parent)
        self.assertTrue(check['backup_reused'])
        self.assertEqual(Path(check['backup_root']), backup)
        with patch.object(common, 'copy_backup') as copy:
            result = patch_update.update(self.game, self.new_payload, apply=True, backup_parent=parent)
        copy.assert_not_called()
        self.assertEqual(result['status'], 'updated')
        self.assertEqual(common.uninstall(self.game, apply=True)['status'], 'uninstalled')

    def test_backup_parent_inside_game_is_refused_before_writing(self):
        payload = self.native_install_payload()
        before = common.game_inventory(self.game)
        with self.assertRaisesRegex(ValueError, 'Backup parent must be outside'):
            common.install(self.game, payload, apply=True, backup_parent=self.game/'mods')
        self.assertEqual(common.game_inventory(self.game), before)

    def test_install_leaves_an_outdated_prepared_default_backup_intact(self):
        payload = self.native_install_payload()
        self.interrupt_backup(payload, None, False, 'marker')
        prefix = self.game.name + '_KO_backup_'
        backup, = (p for p in self.base.iterdir() if p.name.startswith(prefix))
        before = common.tree(backup)
        (self.game/'user-file.txt').write_text('new file since backup', encoding='utf-8')
        result = common.install(self.game, payload, apply=True)
        self.assertEqual(result['status'], 'installed')
        self.assertNotEqual(Path(result['backup_root']), backup)
        self.assertEqual(common.tree(backup), before)

    def test_update_recovery_reports_conflicts_before_restoring_files(self):
        self.install(native=True)
        context = multiprocessing.get_context('spawn')
        ready, exit_now = context.Event(), context.Event()
        exit_now.set()
        child = context.Process(target=exit_after_replacing_file, args=(
            self.game, self.new_payload, self.update_backup, self.sources, ready, exit_now, 2,
        ))
        child.start()
        try:
            child.join(20)
            self.assertEqual(child.exitcode, 75)
        finally:
            if child.is_alive():
                child.terminate()
                child.join(10)
            child.close()
        journal = common.read_json(self.update_backup/patch_update.JOURNAL)
        conflict = journal['actions'][1]['path']
        (self.game/conflict).write_bytes(b'changed outside the patch')
        before = common.game_inventory(self.game)
        for apply in (False, True):
            with self.assertRaisesRegex(ValueError, 'files changed outside the patch') as error:
                release_install.recover_local(self.game, apply=apply)
            self.assertIn(conflict, str(error.exception))
            self.assertEqual(common.game_inventory(self.game), before)

    def test_mismatched_steam_build_refuses_install_and_update(self):
        steamapps = self.base/'steamapps'
        game = steamapps/'common'/self.game.name
        game.parent.mkdir(parents=True)
        self.game.rename(game)
        self.game = game
        self.install()
        clean_game = self.game.with_name('clean game')
        shutil.copytree(self.original_backup/'original', clean_game)
        appmanifest = steamapps/'appmanifest_252610.acf'
        appmanifest.write_text('"AppState"\n{\n\t"buildid"\t"99999"\n}\n', encoding='utf-8')
        with patch.object(common, 'patch_bytes', return_value=self.patched_exe):
            with self.assertRaisesRegex(ValueError, 'Steam build mismatch: installed 99999'):
                common.install(clean_game, self.new_payload, apply=False)
        with self.assertRaisesRegex(ValueError, 'Steam build mismatch: installed 99999'):
            self.update(apply=False)
        with self.assertRaisesRegex(ValueError, 'Steam build mismatch: installed 99999'):
            self.update()
        self.assertFalse(self.update_backup.exists())
        self.assertFalse((clean_game/common.STATE_FILE).exists())
        appmanifest.write_text(f'"AppState"\n{{\n\t"buildid"\t"{STEAM_BUILD}"\n}}\n', encoding='utf-8')
        with patch.object(common, 'patch_bytes', return_value=self.patched_exe):
            self.assertEqual(common.install(clean_game, self.new_payload, apply=False)['game_build'], STEAM_BUILD)
        self.assertEqual(self.update()['status'], 'updated')

    def test_repeated_update_skips_backup_and_preserves_state(self):
        self.install()
        self.update()
        before = common.tree(self.game)
        original = common.tree(self.update_backup)
        for apply in (False, True):
            result = self.update(apply=apply)
            self.assertEqual(result['status'], 'already-up-to-date')
            self.assertIsNone(result['backup_root'])
            self.assertEqual((result['changed_files'], result['added_files'], result['removed_files']), (0, 0, 0))
        self.update_backup = self.base/'unused backup'
        self.assertEqual(self.update()['status'], 'already-up-to-date')
        self.assertFalse(self.update_backup.exists())
        self.assertEqual(common.tree(self.game), before)
        self.assertEqual(common.tree(self.base/'update backup'), original)

    def test_moved_game_and_backup_relink_when_patch_is_current(self):
        self.install()
        self.update()
        moved_game = self.game.rename(self.base/'moved game')
        moved_backup = self.update_backup.rename(self.base/'moved backup')
        before = common.read_json(moved_game/common.STATE_FILE)
        with self.assertRaisesRegex(ValueError, 'Backup installation manifest changed'):
            patch_update.update(moved_game, self.new_payload, existing_backup_root=self.original_backup)
        check = patch_update.update(moved_game, self.new_payload, existing_backup_root=moved_backup)
        self.assertEqual(check['status'], 'already-up-to-date')
        self.assertEqual(common.read_json(moved_game/common.STATE_FILE), before)
        result = patch_update.update(moved_game, self.new_payload, apply=True, existing_backup_root=moved_backup)
        self.assertTrue(result['paths_relinked'])
        self.assertEqual(common.read_json(moved_game/common.STATE_FILE)['backup_root'], str(moved_backup))
        self.assertEqual(common.uninstall(moved_game, apply=True)['status'], 'uninstalled')

    def test_moved_backup_can_be_used_for_changed_update(self):
        self.install()
        moved_backup = self.original_backup.rename(self.base/'moved backup')
        arguments = (self.game, self.new_payload, self.update_backup)
        result = patch_update.update(*arguments, apply=True, existing_backup_root=moved_backup)
        self.assertEqual(result['status'], 'updated')
        self.assertEqual(result['previous_backup_root'], str(moved_backup))
        self.assertEqual(common.tree(moved_backup), self.old_backup)
        self.assertEqual(common.uninstall(self.game, apply=True)['status'], 'uninstalled')

    def test_update_reports_space_and_stops_before_copying_if_insufficient(self):
        self.install()
        self.update_backup = self.base/'new backup parent'/'backup'
        free = 1
        with patch.object(common.shutil, 'disk_usage', return_value=SimpleNamespace(free=free)) as usage:
            check = self.update(apply=False)
            usage.assert_called_once_with(self.base)
            self.assertEqual(check['backup_free_bytes'], free)
            self.assertGreater(check['backup_required_bytes'], free)
            self.assertFalse(check['backup_space_sufficient'])
            with self.assertRaisesRegex(ValueError, 'Insufficient backup space'):
                self.update()
        self.assertFalse(self.update_backup.parent.exists())
        result = self.update()
        files, _ = common.tree(self.update_backup)
        self.assertEqual(result['backup_required_bytes'], sum(file['size'] for file in files.values()))

    def test_refuses_altered_installed_file(self):
        self.install()
        (self.game/'mods/DRTC_KO/package.json').write_bytes(b'local edit')
        before = common.game_inventory(self.game)
        with self.assertRaisesRegex(ValueError, 'Installed file was modified'):
            self.update()
        self.assertEqual(common.game_inventory(self.game), before)
        self.assertFalse(self.update_backup.exists())

    def test_refuses_altered_original_backup(self):
        self.install()
        (self.original_backup/'original/prog.exe').write_bytes(b'corrupt backup')
        before = common.game_inventory(self.game)
        with self.assertRaisesRegex(ValueError, 'Full original backup hash'):
            self.update()
        self.assertEqual(common.game_inventory(self.game), before)
        self.assertFalse(self.update_backup.exists())

    def test_refuses_altered_payload(self):
        self.install()
        (self.new_payload/'DRTC_KO/package.json').write_bytes(b'corrupt payload')
        before = common.game_inventory(self.game)
        with self.assertRaisesRegex(ValueError, 'Payload file SHA-256 mismatch'):
            self.update()
        self.assertEqual(common.game_inventory(self.game), before)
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
        self.new_payload = self.base/'third payload'
        self.payload(self.new_payload, native=False, new=True, package=b'third package')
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
