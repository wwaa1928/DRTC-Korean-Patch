"""Filesystem transaction regressions; no game files or Windows process APIs."""
from contextlib import redirect_stdout
import io
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import installer_common as common
from tools import release_install


def exit_after_write(game, destination, prepared):
    write = common.atomic_write

    def write_and_exit(path, data, **kwargs):
        write(path, data, **kwargs)
        if path == destination:
            os._exit(75)

    with patch.object(common, 'atomic_write', side_effect=write_and_exit), patch.object(common, 'assert_not_running'):
        if prepared is None:
            common.uninstall(game, apply=True)
        else:
            with patch.object(common, 'preflight', return_value=prepared):
                common.install(game, prepared[1], apply=True)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        # The real preflight returns canonical paths, including for Windows short names.
        self.base=Path(self.temp.name).resolve()
        self.game=self.base/'game';self.game.mkdir()
        self.backup=self.base/'backup'
        self.original_exe=b'original executable fixture'
        self.installed_exe=b'installed executable fixture'
        (self.game/'prog.exe').write_bytes(self.original_exe)
        self.changes=[
            {'path':'mods/ko.txt','original_sha256':None,
             'installed_sha256':common.sha(b'translated fixture'),'payload_source':'DRTC_KO/ko.txt'},
            {'path':'prog.exe','original_sha256':common.sha(self.original_exe),
             'installed_sha256':common.sha(self.installed_exe),'payload_source':None}]
        self.addCleanup(patch.stopall)
        patch.object(common,'assert_not_running').start()

    def prepared_install(self):
        payload=self.base/'payload'
        payload.mkdir(exist_ok=True)
        (payload/'DRTC_KO').mkdir(exist_ok=True)
        (payload/'DRTC_KO/ko.txt').write_bytes(b'translated fixture')
        (payload/'manifest.json').write_text('{}')
        snapshot,dirs=common.game_inventory(self.game)
        return (self.game,payload,self.backup,{'game_build':'24936165'},
                snapshot,dirs,self.changes,self.installed_exe)

    def install(self,**kwargs):
        prepared = self.prepared_install()
        with patch.object(common,'preflight',return_value=prepared):
            payload = prepared[1]
            return common.install(self.game,payload,apply=True,**kwargs)

    def record(self):
        state=common.read_json(self.game/common.STATE_FILE)
        path=self.backup/common.BACKUP_MANIFEST
        self.assertEqual(state['manifest_sha256'],common.file_sha(path))
        return common.read_json(path)

    def assert_installed(self):
        self.assertEqual((self.game/'prog.exe').read_bytes(),self.installed_exe)
        self.assertEqual((self.game/'mods/ko.txt').read_bytes(),b'translated fixture')
        self.assertEqual(self.record()['status'],'installed')
        self.assertFalse((self.game/common.LOCK_FILE).exists())

    def interrupt_once(self,after):
        write=common.atomic_write
        fired=False
        def replacement(path,data):
            nonlocal fired
            if path==self.game/'prog.exe' and not fired:
                fired=True
                if after:write(path,data)
                raise KeyboardInterrupt('Ctrl+C fixture')
            return write(path,data)
        return patch.object(common,'atomic_write',side_effect=replacement)

    def test_install_interrupt_before_replace(self):
        self.check_install_interrupt(False)

    def test_install_interrupt_after_replace(self):
        self.check_install_interrupt(True)

    def check_install_interrupt(self,after):
        with self.interrupt_once(after),self.assertRaises(ValueError):self.install()
        self.assertEqual((self.game/'prog.exe').read_bytes(),self.original_exe)
        self.assertFalse((self.game/'mods').exists())
        self.assertFalse((self.game/common.STATE_FILE).exists())
        self.assertFalse((self.game/common.LOCK_FILE).exists())
        self.assertEqual(common.read_json(self.backup/common.BACKUP_MANIFEST)['status'],'rolled-back')

    def test_install_incomplete_rollback_can_be_removed(self):
        write=common.atomic_write
        calls=0
        def fail(path,data):
            nonlocal calls
            if path==self.game/'prog.exe':
                calls+=1
                if calls==1:
                    write(path,data)
                    raise KeyboardInterrupt('Ctrl+C fixture')
                raise PermissionError('Locked executable fixture')
            return write(path,data)
        with patch.object(common,'atomic_write',side_effect=fail),self.assertRaises(ValueError):self.install()
        self.assertEqual(self.record()['status'],'rollback-incomplete')
        result=common.uninstall(self.game,apply=True)
        self.assertEqual(result['status'],'uninstalled')
        self.assertEqual((self.game/'prog.exe').read_bytes(),self.original_exe)
        self.assertFalse((self.game/common.STATE_FILE).exists())

    def test_uninstall_interrupt_before_replace(self):
        self.check_uninstall_interrupt(False)

    def test_uninstall_interrupt_after_replace(self):
        self.check_uninstall_interrupt(True)

    def check_uninstall_interrupt(self,after):
        self.install()
        with self.interrupt_once(after),self.assertRaises(ValueError):common.uninstall(self.game,apply=True)
        self.assert_installed()
        self.assertEqual(common.uninstall(self.game,apply=True)['status'],'uninstalled')

    def test_uninstall_interrupt_after_unlink(self):
        self.install()
        unlink=Path.unlink
        fired=False
        def interrupted(path,*args,**kwargs):
            nonlocal fired
            unlink(path,*args,**kwargs)
            if path==self.game/'mods/ko.txt' and not fired:
                fired=True
                raise KeyboardInterrupt('Ctrl+C fixture')
        with patch.object(Path,'unlink',interrupted),self.assertRaises(ValueError):common.uninstall(self.game,apply=True)
        self.assert_installed()

    def test_cleanup_error_restores_retryable_installation(self):
        self.install()
        with patch.object(common,'remove_empty_dirs',side_effect=OSError('Locked directory fixture')),self.assertRaises(ValueError):
            common.uninstall(self.game,apply=True)
        self.assert_installed()

    def make_incomplete_removal(self):
        self.install()
        write=common.atomic_write
        calls=0
        def fail(path,data):
            nonlocal calls
            if path==self.game/'prog.exe':
                calls+=1
                if calls==2:raise PermissionError('Locked executable fixture')
            return write(path,data)
        with patch.object(common,'atomic_write',side_effect=fail),patch.object(common,'remove_empty_dirs',side_effect=OSError('Locked directory fixture')),self.assertRaises(ValueError):
            common.uninstall(self.game,apply=True)
        self.assertEqual(self.record()['status'],'rollback-incomplete')

    def test_incomplete_removal_can_finish_without_touching_other_files(self):
        self.make_incomplete_removal()
        (self.game/'user-save.txt').write_bytes(b'new player progress')
        before=common.tree(self.game)
        common.uninstall(self.game,apply=False)
        self.assertEqual(common.tree(self.game),before)
        self.assertEqual(common.uninstall(self.game,apply=True)['status'],'uninstalled')
        self.assertEqual((self.game/'prog.exe').read_bytes(),self.original_exe)
        self.assertFalse((self.game/'mods').exists())
        self.assertEqual((self.game/'user-save.txt').read_bytes(),b'new player progress')

    def test_recovery_refuses_external_changes(self):
        self.make_incomplete_removal()
        (self.game/'mods/ko.txt').write_bytes(b'user changes')
        before=common.tree(self.game)
        with self.assertRaisesRegex(ValueError,'modified or removed'):common.uninstall(self.game,apply=True)
        self.assertEqual(common.tree(self.game),before)

    def test_uninstall_accepts_exe_already_restored_by_steam(self):
        self.install()
        (self.game/'prog.exe').write_bytes(self.original_exe)
        original_mtime = (self.game/'prog.exe').stat().st_mtime_ns
        check = common.uninstall(self.game,apply=False)
        self.assertEqual((check['restore_files'],check['remove_added_files']),(0,1))
        self.assertEqual(common.uninstall(self.game,apply=True)['status'],'uninstalled')
        self.assertEqual((self.game/'prog.exe').read_bytes(),self.original_exe)
        self.assertEqual((self.game/'prog.exe').stat().st_mtime_ns,original_mtime)
        self.assertFalse((self.game/'mods/ko.txt').exists())
        self.assertFalse((self.game/common.STATE_FILE).exists())

    def test_uninstall_refuses_unknown_exe(self):
        self.install()
        (self.game/'prog.exe').write_bytes(b'different Steam executable fixture')
        with self.assertRaisesRegex(ValueError,'modified or removed'):common.uninstall(self.game,apply=True)

    def test_interrupt_after_final_state_unlink_restores_record(self):
        self.install()
        unlink=Path.unlink
        fired=False
        def interrupted(path,*args,**kwargs):
            nonlocal fired
            unlink(path,*args,**kwargs)
            if path==self.game/common.STATE_FILE and not fired:
                fired=True
                raise KeyboardInterrupt('Ctrl+C fixture')
        with patch.object(Path,'unlink',interrupted),self.assertRaises(ValueError):common.uninstall(self.game,apply=True)
        self.assert_installed()

    def test_normal_install_and_uninstall(self):
        self.install();self.assert_installed()
        self.assertEqual(common.uninstall(self.game,apply=True)['status'],'uninstalled')
        self.assertEqual((self.game/'prog.exe').read_bytes(),self.original_exe)
        self.assertFalse((self.game/common.STATE_FILE).exists())
        self.assertFalse((self.game/common.LOCK_FILE).exists())
        self.assertFalse((self.game/'mods').exists())

    def test_install_reports_disk_space_and_stops_before_copy_if_insufficient(self):
        self.backup = self.base/'new backup parent'/'backup'
        prepared = self.prepared_install()
        before = common.game_inventory(self.game)
        with patch.object(common, 'preflight', return_value=prepared), \
             patch.object(common.shutil, 'disk_usage', return_value=SimpleNamespace(free=0)) as usage:
            check = common.install(self.game, prepared[1])
            usage.assert_called_once_with(self.base)
            self.assertEqual(check['backup_free_bytes'], 0)
            self.assertGreater(check['backup_required_bytes'], check['original_bytes'])
            self.assertFalse(check['backup_space_sufficient'])
            with self.assertRaisesRegex(ValueError, 'Insufficient backup space'):
                common.install(self.game, prepared[1], apply=True)
        self.assertFalse(self.backup.parent.exists())
        self.assertEqual(common.game_inventory(self.game), before)

    def test_install_preserves_an_unowned_backup_workspace(self):
        workspace, _ = common.backup_workspace(self.game, self.backup)
        workspace.mkdir()
        other_file = workspace/'unrelated.txt'
        other_file.write_text('keep this file', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Backup staging folder is already in use'):
            self.install()
        self.assertEqual(other_file.read_text(encoding='utf-8'), 'keep this file')
        self.assertFalse(self.backup.exists())

    def test_ordinary_error_rollback(self):
        self.install()
        with self.assertRaises(ValueError):common.uninstall(self.game,apply=True,_fail_after=1)
        self.assert_installed()

    def force_exit(self, destination, prepared=None):
        context = multiprocessing.get_context('spawn')
        child = context.Process(target=exit_after_write, args=(self.game, destination, prepared))
        child.start()
        child.join(20)
        if child.is_alive():
            child.terminate()
            child.join(10)
        self.assertEqual(child.exitcode, 75)
        child.close()
        self.assertTrue((self.game/common.LOCK_FILE).is_file())
        self.assertTrue((self.game/common.TRANSACTION_FILE).is_file())

    def test_recover_first_install_after_hard_exit(self):
        before = common.game_inventory(self.game)
        self.force_exit(self.game/'mods/ko.txt', self.prepared_install())
        self.assertFalse((self.game/common.STATE_FILE).exists())
        self.assertTrue((self.game/'mods/ko.txt').is_file())
        self.assertEqual(release_install.install_local(self.game, None)['status'], 'recovery-pending')
        self.assertTrue((self.game/common.TRANSACTION_FILE).exists())
        self.assertEqual(release_install.install_local(self.game, None, apply=True)['status'], 'rolled-back')
        self.assertEqual(common.game_inventory(self.game), before)
        self.assertFalse((self.game/common.TRANSACTION_FILE).exists())
        self.assertEqual(common.read_json(self.backup/common.BACKUP_MANIFEST)['status'], 'rolled-back')
        self.backup = self.base/'second backup'
        self.install()
        self.assert_installed()

    def test_finish_uninstall_after_manifest_write_hard_exit(self):
        self.install()
        self.force_exit(self.backup/common.BACKUP_MANIFEST)
        self.assertTrue((self.game/common.STATE_FILE).exists())
        self.assertEqual(common.read_json(self.backup/common.BACKUP_MANIFEST)['status'], 'uninstalled')
        self.assertEqual(common.uninstall(self.game)['status'], 'recovery-pending')
        self.assertTrue((self.game/common.STATE_FILE).exists())
        args = ['install.py', '--game-root', str(self.game), '--recover']
        for flag, status in (('--check', 'recovery-pending'), ('--apply', 'uninstalled')):
            stdout = io.StringIO()
            with patch('sys.argv', [*args, flag]), redirect_stdout(stdout):
                self.assertEqual(release_install.main(), 0)
            result = json.loads(stdout.getvalue())
            self.assertEqual(result['mode'], 'uninstall')
            self.assertEqual(result['status'], status)
        self.assertEqual((self.game/'prog.exe').read_bytes(), self.original_exe)
        for name in (common.STATE_FILE, common.LOCK_FILE, common.TRANSACTION_FILE, 'mods'):
            self.assertFalse((self.game/name).exists(), name)

    def test_help_and_recovery_work_without_site_packages(self):
        self.install()
        self.force_exit(self.backup/common.BACKUP_MANIFEST)
        script = Path(__file__).resolve().parents[1]/'install.py'
        command = [sys.executable, '-E', '-S', '-X', 'utf8', str(script)]
        help_result = subprocess.check_output([*command, '--help'], encoding='utf-8')
        self.assertIn('--recover', help_result)
        recovered = subprocess.check_output(
            [*command, '--game-root', str(self.game), '--recover', '--apply'], encoding='utf-8',
        )
        self.assertEqual(json.loads(recovered)['status'], 'uninstalled')

    def test_uninstall_moved_game_and_backup(self):
        self.install()
        moved_game = self.game.rename(self.base/'moved game')
        moved_backup = self.backup.rename(self.base/'moved backup')
        with self.assertRaisesRegex(ValueError, 'specify --existing-backup-root'):
            common.uninstall(moved_game)
        result = common.uninstall(moved_game, existing_backup_root=moved_backup)
        self.assertEqual(result['restore_files'], 1)
        self.assertEqual(common.uninstall(moved_game, apply=True, existing_backup_root=moved_backup)['status'],
                         'uninstalled')
        self.assertEqual((moved_game/'prog.exe').read_bytes(), self.original_exe)
        self.assertFalse((moved_game/'mods/ko.txt').exists())


if __name__=='__main__':unittest.main()
