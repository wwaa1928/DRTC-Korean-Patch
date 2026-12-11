"""Test Steam discovery and launcher decisions without opening a desktop window."""
from contextlib import redirect_stdout
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from tools import windows_installer


class WindowsInstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()

    def record_install(self, game):
        backup = self.base / 'backup'
        backup.mkdir()
        manifest = backup / windows_installer.BACKUP_MANIFEST
        manifest.write_bytes(b'{}')
        state = {'game_root': str(game), 'backup_root': str(backup),
                 'manifest_sha256': windows_installer.file_sha(manifest)}
        (game / windows_installer.STATE_FILE).write_text(json.dumps(state), encoding='utf-8')
        return backup

    def test_invalid_game_folder_can_be_reselected(self):
        game = self.base / 'game'
        game.mkdir()
        (game / 'prog.exe').touch()
        dialogs, messages = Mock(), Mock()
        dialogs.askdirectory.side_effect = [str(self.base), str(game)]
        with patch.object(windows_installer, 'steam_roots', return_value=[]):
            self.assertEqual(windows_installer.choose_game(dialogs, messages), game)
        messages.showerror.assert_called_once()

    def test_current_patch_relinks_moved_backup_only_after_confirmation(self):
        game = self.base / 'game'
        game.mkdir()
        moved = self.record_install(game).rename(self.base / '이동한 백업')
        (self.base / windows_installer.BACKUP_MANIFEST).write_bytes(b'wrong')
        check = {'status': 'already-up-to-date', 'previous_backup_root': str(moved)}
        dialogs, messages = Mock(), Mock()
        dialogs.askdirectory.side_effect = [str(self.base), str(moved), str(moved)]
        messages.askokcancel.side_effect = [False, True]
        with patch.object(windows_installer, 'choose_game', return_value=game),              patch.object(windows_installer, 'choose_loader', return_value=self.base),              patch.object(windows_installer, 'patch_python', return_value='python'),              patch.object(windows_installer, 'run_patch', side_effect=[check, check, {**check, 'paths_relinked': True}]) as run:
            for _ in range(2):
                windows_installer.install_with_dialogs(dialogs, messages, lambda game: 'update', Mock())
        messages.showerror.assert_called_once()
        args = ['--game-root', str(game), '--existing-backup-root', str(moved), '--loader-root', str(self.base), '--update']
        self.assertEqual(run.call_args_list, [call('python', args, flag, script='install.py')
                                             for flag in ('--check', '--check', '--apply')])
        self.assertIn('저장했습니다', messages.showinfo.call_args.args[1])

    def test_moved_game_removal_can_cancel_or_use_existing_backup(self):
        game = self.base / 'game'
        game.mkdir()
        backup = self.record_install(game)
        moved = game.rename(self.base / 'moved game')
        dialogs, messages = Mock(), Mock()
        dialogs.askdirectory.side_effect = ['', str(backup)]
        check = {'mode': 'uninstall', 'restore_files': 1, 'remove_added_files': 1}
        with patch.object(windows_installer, 'choose_game', return_value=moved),              patch.object(windows_installer, 'run_patch', side_effect=[check, {'status': 'uninstalled'}]) as run:
            windows_installer.install_with_dialogs(dialogs, messages, lambda game: 'uninstall', Mock())
            run.assert_not_called()
            windows_installer.install_with_dialogs(dialogs, messages, lambda game: 'uninstall', Mock())
        args = ['--game-root', str(moved), '--existing-backup-root', str(backup)]
        self.assertEqual(run.call_args_list, [call(Path(windows_installer.sys.executable), args, flag, script='uninstall.py')
                                             for flag in ('--check', '--apply')])

    def test_detects_game_in_custom_steam_library(self):
        steam = self.base / 'Steam'
        (steam / 'steamapps').mkdir(parents=True)
        library = self.base / '다른 Steam 라이브러리'
        (library / 'steamapps').mkdir(parents=True)
        escaped = str(library).replace('\\', '\\\\')
        (steam / 'steamapps' / 'libraryfolders.vdf').write_text(
            f'"libraryfolders"\n{{\n"1"\n{{\n"path" "{escaped}"\n}}\n}}\n', encoding='utf-8',
        )
        name = '사용자 지정 게임 폴더'
        (library / 'steamapps' / 'appmanifest_252610.acf').write_text(
            f'"AppState"\n{{\n"installdir" "{name}"\n}}\n', encoding='utf-8',
        )
        game = library / 'steamapps' / 'common' / name
        game.mkdir(parents=True)
        (game / 'prog.exe').touch()
        self.assertEqual(windows_installer.steam_game_folders([steam, library]), [game])

    def test_can_select_the_extracted_loader_parent(self):
        loader = self.base / '1.MOD LOADER'
        (loader / 'mods').mkdir(parents=True)
        (loader / 'dr2c-gadget.dll').touch()
        self.assertEqual(windows_installer.loader_folder(self.base), loader)
        self.assertEqual(windows_installer.loader_folder(loader), loader)

    def test_loader_preference_survives_a_new_release_folder(self):
        loader = self.base / '1.MOD LOADER'
        (loader / 'mods').mkdir(parents=True)
        (loader / 'dr2c-gadget.dll').touch()
        select_folder = Mock(side_effect=lambda verify: verify(str(self.base)))
        appdata = self.base / 'appdata'
        with patch.dict(windows_installer.os.environ, {'LOCALAPPDATA': str(appdata)}), \
             patch.object(windows_installer, 'verified_loader', return_value=(loader, {})) as verify:
            self.assertEqual(windows_installer.choose_loader(self.base / 'game', select_folder), loader)
            settings = windows_installer.settings_path()
            saved = json.loads(settings.read_text(encoding='utf-8'))
            self.assertEqual(saved, {'loader_root': str(loader)})
            with patch.object(windows_installer, 'ROOT', self.base / 'new release'):
                self.assertEqual(windows_installer.choose_loader(self.base / 'game', select_folder), loader)
        select_folder.assert_called_once()
        self.assertEqual(verify.call_args_list, [call(loader), call(loader)])

    def test_invalid_saved_loader_is_replaced_only_after_verification(self):
        old = self.base / 'old loader'
        new = self.base / 'new loader'
        select_folder = Mock(side_effect=lambda verify: verify(str(new)))
        with patch.dict(windows_installer.os.environ, {'LOCALAPPDATA': str(self.base / 'appdata')}), \
             patch.object(windows_installer, 'loader_folder', side_effect=lambda folder: folder), \
             patch.object(windows_installer, 'verified_loader',
                          side_effect=[ValueError('stale'), (new, {})]) as verify:
            settings = windows_installer.settings_path()
            settings.parent.mkdir(parents=True)
            settings.write_text(json.dumps({'loader_root': str(old)}), encoding='utf-8')
            self.assertEqual(windows_installer.choose_loader(self.base / 'game', select_folder), new)
            self.assertEqual(json.loads(settings.read_text(encoding='utf-8')), {'loader_root': str(new)})
        self.assertEqual(verify.call_args_list, [call(old), call(new)])

    def test_loader_guide_opens_download_and_retries_invalid_folder_in_place(self):
        dialog = Mock()
        widgets = Mock()
        tk = SimpleNamespace(Toplevel=Mock(return_value=dialog), ttk=widgets)
        files = Mock()
        files.askdirectory.side_effect = ['', 'bad folder', 'good folder']
        messages = Mock()
        loader = self.base / '1.MOD LOADER'
        verify = Mock(side_effect=[ValueError('hash mismatch'), loader])

        def use_guide():
            buttons = {c.kwargs['text']: c.kwargs['command'] for c in widgets.Button.call_args_list}
            buttons['로더 받기']()
            buttons['폴더 선택']()
            buttons['폴더 선택']()
            dialog.destroy.assert_not_called()
            buttons['폴더 선택']()

        dialog.wait_window.side_effect = use_guide
        with patch.dict('sys.modules', {'tkinter': tk}), \
             patch.object(windows_installer.webbrowser, 'open_new_tab', return_value=True) as browse:
            self.assertEqual(windows_installer.show_loader_guide(Mock(), files, messages, verify), loader)
        browse.assert_called_once_with(windows_installer.LOADER_DOWNLOAD_URL)
        self.assertEqual(verify.call_args_list, [call('bad folder'), call('good folder')])
        messages.showerror.assert_called_once()
        self.assertIn('hash mismatch', messages.showerror.call_args.args[1])
        self.assertEqual(messages.showerror.call_args.kwargs['parent'], dialog)
        dialog.destroy.assert_called_once()

    def test_loader_guide_shows_download_address_if_browser_cannot_open(self):
        dialog, widgets, messages, verify = Mock(), Mock(), Mock(), Mock()
        tk = SimpleNamespace(Toplevel=Mock(return_value=dialog), ttk=widgets)

        def cancel_guide():
            buttons = {c.kwargs['text']: c.kwargs['command'] for c in widgets.Button.call_args_list}
            buttons['로더 받기']()
            buttons['취소']()

        dialog.wait_window.side_effect = cancel_guide
        with patch.dict('sys.modules', {'tkinter': tk}), \
             patch.object(windows_installer.webbrowser, 'open_new_tab', return_value=False):
            self.assertIsNone(windows_installer.show_loader_guide(Mock(), Mock(), messages, verify))
        self.assertIn(windows_installer.LOADER_DOWNLOAD_URL, messages.showerror.call_args.args[1])
        verify.assert_not_called()

    def test_checks_then_applies_an_update_after_confirmation(self):
        game = self.base / 'game'
        game.mkdir()
        self.record_install(game)
        dialogs = Mock()
        dialogs.askdirectory.return_value = str(self.base)
        messages = Mock()
        messages.askokcancel.return_value = True
        loader = self.base / '1.MOD LOADER'
        python = self.base / 'python.exe'
        choose_action = Mock(return_value='update')
        check = {'mode': 'update', 'backup_required_bytes': 1000, 'backup_free_bytes': 2000,
                 'changed_files': 3, 'added_files': 1, 'removed_files': 2,
                 'backup_space_sufficient': True, 'backup_root': str(self.base / 'update backup')}
        actual = self.base / 'update backup 2'
        with TextIOWrapper(BytesIO(), encoding='cp1252') as console, redirect_stdout(console), \
             patch.object(windows_installer, 'choose_game', return_value=game), \
             patch.object(windows_installer, 'choose_loader', return_value=loader), \
             patch.object(windows_installer, 'patch_python', return_value=python), \
             patch.object(windows_installer, 'run_patch', side_effect=[check, {'status': 'updated', 'backup_root': str(actual)}]) as run:
            windows_installer.install_with_dialogs(dialogs, messages, choose_action, Mock())
        arguments = ['--game-root', str(game), '--loader-root', str(loader), '--update']
        self.assertEqual(run.call_args_list, [call(python, arguments, flag, script='install.py')
                                             for flag in ('--check', '--apply')])
        choose_action.assert_called_once_with(game)
        self.assertIn('파일 변경 3개 · 추가 1개 · 삭제 2개', messages.askokcancel.call_args.args[1])
        self.assertIn(str(actual), messages.showinfo.call_args.args[1])
        messages.showinfo.assert_called_once()

    def test_insufficient_space_prompts_for_a_new_backup_location_and_rechecks(self):
        game = self.base / 'game'
        game.mkdir()
        parent = self.base / 'another drive'
        parent.mkdir()
        loader = self.base / 'loader'
        python = self.base / 'python.exe'
        original = self.base / 'game_KO_backup'
        destination = parent / original.name
        dialogs = Mock()
        dialogs.askdirectory.return_value = str(parent)
        messages = Mock()
        messages.askokcancel.return_value = True
        choose_action = Mock()
        insufficient = {'mode': 'install', 'backup_root': str(original),
                        'backup_required_bytes': 1000, 'backup_free_bytes': 100, 'backup_space_sufficient': False}
        sufficient = {**insufficient, 'backup_root': str(destination), 'backup_free_bytes': 2000,
                      'backup_space_sufficient': True}
        with patch.object(windows_installer, 'choose_game', return_value=game), \
             patch.object(windows_installer, 'choose_loader', return_value=loader), \
             patch.object(windows_installer, 'patch_python', return_value=python), \
             patch.object(windows_installer, 'run_patch', side_effect=[insufficient, sufficient, {'status': 'installed'}]) as run:
            windows_installer.install_with_dialogs(dialogs, messages, choose_action, Mock())
        initial = ['--game-root', str(game), '--loader-root', str(loader)]
        changed = [*initial, '--backup-parent', str(parent)]
        self.assertEqual(run.call_args_list, [
            call(python, initial, '--check', script='install.py'),
            call(python, changed, '--check', script='install.py'),
            call(python, changed, '--apply', script='install.py'),
        ])
        self.assertIn(str(destination), messages.askokcancel.call_args.args[1])
        choose_action.assert_not_called()

    def test_cancelling_backup_selection_does_not_apply_the_patch(self):
        game = self.base / 'game'
        loader = self.base / 'loader'
        python = self.base / 'python.exe'
        dialogs = Mock()
        dialogs.askdirectory.return_value = ''
        messages = Mock()
        messages.askokcancel.return_value = True
        insufficient = {'mode': 'install', 'backup_root': str(self.base / 'backup'),
                        'backup_required_bytes': 1000, 'backup_free_bytes': 0, 'backup_space_sufficient': False}
        with patch.object(windows_installer, 'choose_game', return_value=game), \
             patch.object(windows_installer, 'choose_loader', return_value=loader), \
             patch.object(windows_installer, 'patch_python', return_value=python), \
             patch.object(windows_installer, 'run_patch', return_value=insufficient) as run:
            windows_installer.install_with_dialogs(dialogs, messages, Mock(), Mock())
        run.assert_called_once_with(python, ['--game-root', str(game), '--loader-root', str(loader)],
                                    '--check', script='install.py')
        messages.showinfo.assert_not_called()

    def test_can_choose_another_location_instead_of_cleaning_an_incomplete_backup(self):
        python = self.base / 'python.exe'
        parent = self.base / 'another drive'
        args = ['--game-root', str(self.base / 'game')]
        dialogs = Mock()
        dialogs.askdirectory.return_value = str(parent)
        messages = Mock()
        messages.askyesnocancel.return_value = False
        incomplete = {'mode': 'install', 'backup_root': str(self.base / 'backup'), 'backup_required_bytes': 1000,
                      'backup_free_bytes': 0, 'backup_space_sufficient': False, 'backup_cleanup_pending': True}
        sufficient = {'mode': 'install', 'backup_root': str(parent / 'backup'), 'backup_required_bytes': 1000,
                      'backup_free_bytes': 2000, 'backup_space_sufficient': True}
        with patch.object(windows_installer, 'run_patch', side_effect=[incomplete, sufficient]) as run:
            result = windows_installer.check_operation(python, args, 'install.py', dialogs, messages)
        new_args = [*args, '--backup-parent', str(parent)]
        self.assertEqual(result, (sufficient, new_args))
        self.assertEqual(run.call_args_list, [call(python, current, '--check', script='install.py')
                                             for current in (args, new_args)])

    def test_removal_uses_the_existing_cli_without_loader_or_virtualenv(self):
        game = self.base / 'game'
        game.mkdir()
        self.record_install(game)
        dialogues = Mock()
        messages = Mock()
        messages.askokcancel.side_effect = [False, True]
        choose_action = Mock(return_value='uninstall')
        check = {'mode': 'uninstall', 'restore_files': 2, 'remove_added_files': 3}
        with patch.object(windows_installer, 'choose_game', return_value=game), \
             patch.object(windows_installer, 'choose_loader') as loader, \
             patch.object(windows_installer, 'patch_python') as prepare, \
             patch.object(windows_installer, 'run_patch', side_effect=[check, check, {'status': 'uninstalled'}]) as run:
            windows_installer.install_with_dialogs(dialogues, messages, choose_action, Mock())
            windows_installer.install_with_dialogs(dialogues, messages, choose_action, Mock())
        args = ['--game-root', str(game)]
        python = Path(windows_installer.sys.executable)
        self.assertEqual(run.call_args_list, [call(python, args, flag, script='uninstall.py')
                                             for flag in ('--check', '--check', '--apply')])
        self.assertIn('복원할 파일 2개', messages.askokcancel.call_args.args[1])
        loader.assert_not_called()
        prepare.assert_not_called()
        messages.showinfo.assert_called_once()

    def test_recovery_can_be_checked_without_a_loader_and_cancelled(self):
        game = self.base / 'game'
        game.mkdir()
        (game / windows_installer.UPDATE_FILE).touch()
        dialogs = Mock()
        messages = Mock()
        choose_action = Mock()
        messages.askokcancel.return_value = False
        with patch.object(windows_installer, 'choose_game', return_value=game), \
             patch.object(windows_installer, 'patch_python') as prepare, \
             patch.object(windows_installer, 'run_patch', return_value={'status': 'recovery-pending', 'mode': 'update'}) as run:
            windows_installer.install_with_dialogs(dialogs, messages, choose_action, Mock())
        run.assert_called_once_with(Path(windows_installer.sys.executable), ['--game-root', str(game), '--recover'],
                                    '--check', script='install.py')
        self.assertIn('이전 패치', messages.askokcancel.call_args.args[1])
        choose_action.assert_not_called()
        dialogs.askdirectory.assert_not_called()
        prepare.assert_not_called()


if __name__ == '__main__':
    unittest.main()
