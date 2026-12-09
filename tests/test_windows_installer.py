"""Test Steam discovery and launcher decisions without opening a desktop window."""
from contextlib import redirect_stdout
from io import BytesIO, TextIOWrapper
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch

from tools import windows_installer


class WindowsInstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()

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

    def test_checks_then_applies_an_update_after_confirmation(self):
        game = self.base / 'game'
        game.mkdir()
        (game / windows_installer.STATE_FILE).touch()
        dialogs = Mock()
        dialogs.askdirectory.return_value = str(self.base)
        messages = Mock()
        messages.askokcancel.return_value = True
        loader = self.base / '1.MOD LOADER'
        python = self.base / 'python.exe'
        check = {'mode': 'update', 'backup_required_bytes': 1000, 'backup_free_bytes': 2000,
                 'backup_space_sufficient': True}
        with TextIOWrapper(BytesIO(), encoding='cp1252') as console, redirect_stdout(console), \
             patch.object(windows_installer, 'choose_game', return_value=game), \
             patch.object(windows_installer, 'loader_folder', return_value=loader), \
             patch.object(windows_installer, 'patch_python', return_value=python), \
             patch.object(windows_installer, 'run_patch', side_effect=[check, {'status': 'updated'}]) as run:
            windows_installer.install_with_dialogs(dialogs, messages)
        arguments = ['--game-root', str(game), '--loader-root', str(loader), '--update']
        self.assertEqual(run.call_args_list, [call(python, arguments, '--check'), call(python, arguments, '--apply')])
        messages.showinfo.assert_called_once()

    def test_recovery_can_be_checked_without_a_loader_and_cancelled(self):
        game = self.base / 'game'
        game.mkdir()
        (game / windows_installer.UPDATE_FILE).touch()
        dialogs = Mock()
        messages = Mock()
        messages.askokcancel.return_value = False
        with patch.object(windows_installer, 'choose_game', return_value=game), \
             patch.object(windows_installer, 'patch_python') as prepare, \
             patch.object(windows_installer, 'run_patch', return_value={'status': 'recovery-pending'}) as run:
            windows_installer.install_with_dialogs(dialogs, messages)
        run.assert_called_once_with(Path(windows_installer.sys.executable), ['--game-root', str(game), '--recover'], '--check')
        dialogs.askdirectory.assert_not_called()
        prepare.assert_not_called()


if __name__ == '__main__':
    unittest.main()
