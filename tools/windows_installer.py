"""Windows folder picker and confirmation for the existing patch CLI."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import venv
import webbrowser

from build_ko import verified_loader

from .installer_common import (BACKUP_MANIFEST, STATE_FILE, TRANSACTION_FILE, UPDATE_FILE,
                               atomic_write, file_sha, json_bytes, paths_overlap, read_json, target)


ROOT = Path(__file__).resolve().parent.parent
TITLE = '데스로드 투 캐나다 한글패치'
DEFAULT_GAME_FOLDER = 'Death Road to Canada'
LOADER_DOWNLOAD_URL = 'https://arkwright1.blog.fc2.com/blog-entry-1576.html'
LIBRARY_PATH = re.compile(r'^\s*"(?:path|\d+)"\s+"([^"\r\n]+)"', re.MULTILINE | re.IGNORECASE)
INSTALL_DIR = re.compile(r'^\s*"installdir"\s+"([^"\\/:\r\n]+)"', re.MULTILINE | re.IGNORECASE)


def steam_roots():
    import winreg

    roots = []
    locations = (
        (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath'),
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Valve\Steam', 'InstallPath'),
    )
    for hive, key, name in locations:
        try:
            with winreg.OpenKey(hive, key) as entry:
                location, _ = winreg.QueryValueEx(entry, name)
        except OSError:
            continue
        if isinstance(location, str) and location:
            roots.append(Path(os.path.expandvars(location)))
    for name in ('ProgramFiles(x86)', 'ProgramFiles'):
        if folder := os.environ.get(name):
            roots.append(Path(folder) / 'Steam')
    return roots


def read_steam_config(path):
    try:
        return path.read_text(encoding='utf-8-sig', errors='replace')
    except OSError:
        return ''


def steam_game_folders(roots):
    libraries = {}
    for root in roots:
        libraries[root] = None
        config = root / 'steamapps' / 'libraryfolders.vdf'
        for value in LIBRARY_PATH.findall(read_steam_config(config)):
            library = Path(value.replace('\\\\', '\\'))
            if library.is_absolute():
                libraries[library] = None

    games = {}
    for library in libraries:
        steamapps = library / 'steamapps'
        manifest = steamapps / 'appmanifest_252610.acf'
        folder = DEFAULT_GAME_FOLDER
        match = INSTALL_DIR.search(read_steam_config(manifest))
        if match and match[1] not in ('.', '..'):
            folder = match[1]
        game = steamapps / 'common' / folder
        if (game / 'prog.exe').is_file():
            games[game.resolve()] = None
    return list(games)


def choose_game(dialogs, messages):
    games = steam_game_folders(steam_roots())
    if len(games) == 1:
        choice = messages.askyesnocancel(
            TITLE, f'{games[0]}\n\n찾은 Steam 게임 폴더를 사용하시겠습니까? 아니요를 누르면 다른 폴더를 선택할 수 있습니다.',
        )
        if choice is None:
            return None
        if choice:
            return games[0]
    initial = games[0] if games else Path.home()
    while True:
        folder = dialogs.askdirectory(title='prog.exe가 들어 있는 Steam 게임 폴더 선택',
                                      initialdir=str(initial), mustexist=True)
        if not folder:
            return None
        initial = Path(folder)
        if (initial / 'prog.exe').is_file():
            return initial.resolve()
        messages.showerror(TITLE, 'prog.exe가 없습니다. Steam에서 관리 → 로컬 파일 보기로 경로를 확인해 주세요.')


def existing_backup_args(game, dialogs, messages):
    """Locate a moved backup. The CLI still verifies the entire backup before use."""
    state = read_json(target(game, STATE_FILE))
    keys = ('game_root', 'backup_root', 'manifest_sha256')
    if not isinstance(state, dict) or not all(isinstance(state.get(k), str) and state[k] for k in keys):
        raise ValueError('한글패치 설치 기록을 읽을 수 없습니다.')
    previous = Path(state['backup_root'])
    if Path(state['game_root']) == game and (previous / BACKUP_MANIFEST).is_file():
        return []
    messages.showinfo(TITLE, f'게임 또는 백업 위치가 바뀌었습니다.\n이전 백업 위치 {previous}\n\n'
                      f'{BACKUP_MANIFEST} 파일과 original 폴더가 있는 기존 백업 폴더를 선택해 주세요.')
    initial = previous if previous.is_dir() else game.parent
    while True:
        folder = dialogs.askdirectory(title='기존 한글패치 백업 폴더 선택', initialdir=str(initial), mustexist=True)
        if not folder:
            return None
        initial = Path(folder)
        try:
            manifest = target(initial, BACKUP_MANIFEST)
            if manifest.is_file() and file_sha(manifest) == state['manifest_sha256']:
                return ['--existing-backup-root', folder]
        except (OSError, ValueError) as error:
            messages.showerror(TITLE, f'백업 기록을 읽을 수 없습니다.\n{error}')
            continue
        messages.showerror(TITLE, f'이 설치와 일치하는 {BACKUP_MANIFEST} 파일이 없습니다. 다른 백업 폴더를 선택해 주세요.')


def loader_folder(folder):
    for candidate in (folder, folder / '1.MOD LOADER'):
        if (candidate / 'dr2c-gadget.dll').is_file() and (candidate / 'mods').is_dir():
            return candidate
    raise ValueError('로더를 압축 해제한 뒤 dr2c-gadget.dll과 mods 폴더가 들어 있는 1.MOD LOADER를 선택해 주세요.')


def settings_path():
    local = os.environ.get('LOCALAPPDATA')
    directory = Path(local) if local else Path.home() / 'AppData' / 'Local'
    return directory / 'DRTC-Korean-Patch' / 'settings.json'


def choose_loader(game, select_folder):
    settings = settings_path()
    game = game.resolve()
    try:
        data = read_json(settings)
        saved = data.get('loader_root') if isinstance(data, dict) else None
        if isinstance(saved, str) and Path(saved).is_absolute():
            verified, _ = verified_loader(Path(saved))
            if not paths_overlap(game, verified):
                console_message(f'저장된 로더 폴더를 사용합니다. {verified}')
                return verified
    except (OSError, ValueError):
        pass  # A moved or invalid loader can be selected again.

    def verify_folder(folder):
        verified, _ = verified_loader(loader_folder(Path(folder)))
        if paths_overlap(game, verified):
            raise ValueError('로더는 게임 폴더와 별도의 위치에 두고 선택해 주세요.')
        return verified

    verified = select_folder(verify_folder)
    if verified is not None:
        try:
            settings.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(settings, json_bytes({'loader_root': str(verified)}))
        except OSError:
            console_message('로더 위치를 설정에 저장하지 못했습니다.', error=True)
    return verified


def show_loader_guide(parent, dialogs, messages, verify_folder):
    import tkinter as tk
    from tkinter import ttk

    dialog = tk.Toplevel(parent)
    dialog.title('모드 로더 준비')
    dialog.resizable(False, False)
    frame = ttk.Frame(dialog, padding=16)
    frame.grid()
    ttk.Label(
        frame, text='배포 페이지에서 V204.2를 받아 게임 폴더 바깥에 압축을 푸세요.',
        justify='left', wraplength=420,
    ).grid(row=0, column=0, sticky='w')
    example = ttk.LabelFrame(frame, text='폴더 선택 예시', padding=(12, 8))
    example.grid(row=1, column=0, sticky='ew', pady=(12, 8))
    ttk.Label(example, text='1.MOD LOADER').grid(row=0, column=0, sticky='w')
    ttk.Label(example, text='dr2c-gadget.dll 파일\nmods 폴더', justify='left').grid(
        row=1, column=0, sticky='w', padx=(20, 0),
    )
    ttk.Label(frame, text='prog_Patch.exe는 건너뛰고 위의 폴더를 선택하세요.').grid(
        row=2, column=0, sticky='w',
    )
    buttons = ttk.Frame(frame)
    buttons.grid(row=3, column=0, sticky='e', pady=(14, 0))
    selected = None

    def close(loader=None):
        nonlocal selected
        selected = loader
        dialog.destroy()

    def open_download():
        try:
            if webbrowser.open_new_tab(LOADER_DOWNLOAD_URL):
                return
        except (OSError, webbrowser.Error):
            pass
        messages.showerror(TITLE, f'브라우저를 열지 못했습니다. 아래 주소를 브라우저에서 여세요.\n\n{LOADER_DOWNLOAD_URL}',
                           parent=dialog)

    def pick_folder():
        folder = dialogs.askdirectory(title='압축을 푼 1.MOD LOADER 폴더 선택', mustexist=True, parent=dialog)
        if not folder:
            return
        try:
            loader = verify_folder(folder)
        except (OSError, ValueError) as error:
            messages.showerror(TITLE, f'선택한 로더를 확인해 주세요.\n\n{error}', parent=dialog)
            return
        close(loader)

    ttk.Button(buttons, text='로더 받기', command=open_download).grid(row=0, column=0, padx=(0, 6))
    select = ttk.Button(buttons, text='폴더 선택', command=pick_folder)
    select.grid(row=0, column=1, padx=(0, 6))
    ttk.Button(buttons, text='취소', command=close).grid(row=0, column=2)
    dialog.protocol('WM_DELETE_WINDOW', close)
    dialog.bind('<Escape>', lambda event: close())
    dialog.grab_set()
    select.focus_set()
    dialog.wait_window()
    return selected


def choose_installed_action(parent, game):
    import tkinter as tk
    from tkinter import ttk

    dialog = tk.Toplevel(parent)
    dialog.title(TITLE)
    dialog.resizable(False, False)
    frame = ttk.Frame(dialog, padding=16)
    frame.grid()
    ttk.Label(frame, text=f'{game}\n\n한글패치가 설치되어 있습니다.', justify='left', wraplength=420).grid(
        row=0, column=0, columnspan=3, sticky='w', pady=(0, 12),
    )
    action = None

    def close(selection=None):
        nonlocal action
        action = selection
        dialog.destroy()

    for column, (label, selection) in enumerate((('업데이트', 'update'), ('제거', 'uninstall'), ('취소', None))):
        button = ttk.Button(frame, text=label, command=lambda mode=selection: close(mode))
        button.grid(row=1, column=column, padx=(0, 6))
        if column == 0:
            button.focus_set()
    dialog.protocol('WM_DELETE_WINDOW', close)
    dialog.bind('<Escape>', lambda event: close())
    dialog.grab_set()
    dialog.wait_window()
    return action


def console_message(message, *, error=False):
    stream = sys.stderr if error else sys.stdout
    text = str(message)
    if stream is None:  # pythonw.exe has no console
        return
    if stream.encoding:
        text = text.encode(stream.encoding, errors='backslashreplace').decode(stream.encoding)
    print(text, file=stream, flush=True)


def patch_python():
    directory = ROOT / '.drtc-venv'
    python = directory / 'Scripts' / 'python.exe'
    if not python.is_file():
        console_message('패치 전용 Python 환경을 준비합니다.')
        venv.EnvBuilder(with_pip=True).create(directory)
    requirements = ROOT / 'requirements.txt'
    installed = directory / 'installed-requirements.txt'
    required = requirements.read_bytes()
    if not installed.is_file() or installed.read_bytes() != required:
        console_message('한글패치에 필요한 Python 패키지를 설치합니다.')
        subprocess.run([str(python), '-m', 'pip', 'install', '-r', str(requirements)], check=True, cwd=ROOT)
        installed.write_bytes(required)
    return python


def run_patch(python, arguments, flag, *, script='install.py'):
    command = [str(python), '-X', 'utf8', str(ROOT / script), *arguments, flag]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, encoding='utf-8', errors='replace')
    if result.stdout:
        console_message(result.stdout.rstrip())
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or '한글패치 명령이 중단됐습니다.')
    return json.loads(result.stdout)


def backup_space_message(check):
    required = check['backup_required_bytes'] / (1024 ** 2)
    free = check['backup_free_bytes'] / (1024 ** 2)
    return f"예상 백업 위치 {check['backup_root']}\n백업에 필요한 공간 {required:,.0f} MiB · 여유 공간 {free:,.0f} MiB"


def check_operation(python, arguments, script, dialogs, messages):
    current_args = arguments
    while True:
        console_message('게임 파일과 백업 상태를 검사합니다.')
        check = run_patch(python, current_args, '--check', script=script)
        if check.get('backup_space_sufficient') is not False:
            return check, current_args
        details = backup_space_message(check)
        if check.get('backup_cleanup_pending'):
            cleanup = messages.askyesnocancel(
                TITLE, f'현재 백업 공간이 부족합니다.\n\n{details}\n\n'
                '예를 누르면 미완성 백업을 정리한 뒤 공간을 다시 검사합니다. 다른 백업 위치를 고르려면 아니요를 누르세요.',
            )
            if cleanup is None:
                return None
            if cleanup:
                return check, current_args
        elif not messages.askokcancel(TITLE, f'백업 공간이 부족합니다.\n\n{details}\n\n다른 백업 위치를 선택하시겠습니까?'):
            return None
        folder = dialogs.askdirectory(title='백업을 저장할 다른 드라이브나 상위 폴더 선택', mustexist=True)
        if not folder:
            return None
        current_args = [*arguments, '--backup-parent', folder]


def install_with_dialogs(dialogs, messages, choose_action, select_loader_folder):
    game = choose_game(dialogs, messages)
    if game is None:
        return
    arguments = ['--game-root', str(game)]
    script = 'install.py'
    if any((game / name).is_file() for name in (TRANSACTION_FILE, UPDATE_FILE)):
        python = Path(sys.executable)
        arguments.append('--recover')
    else:
        action = choose_action(game) if (game / STATE_FILE).is_file() else 'install'
        if action is None:
            return
        if action in ('update', 'uninstall'):
            existing = existing_backup_args(game, dialogs, messages)
            if existing is None:
                return
            arguments.extend(existing)
        if action == 'uninstall':
            python = Path(sys.executable)
            script = 'uninstall.py'
        else:
            loader = choose_loader(game, select_loader_folder)
            if loader is None:
                return
            arguments.extend(['--loader-root', str(loader)])
            if action == 'update':
                arguments.append('--update')
            python = patch_python()

    inspected = check_operation(python, arguments, script, dialogs, messages)
    if inspected is None:
        return
    check, arguments = inspected
    if check.get('status') == 'no-recovery-needed':
        messages.showinfo(TITLE, '복구할 작업이 없습니다. 설치 도우미를 다시 실행해 주세요.')
        return
    if check.get('status') == 'recovery-pending':
        summary = {
            'install': '중단된 설치를 취소하고 원본 게임 파일로 복원하시겠습니까?',
            'update': '중단된 업데이트를 취소하고 이전 패치로 되돌리시겠습니까?',
            'uninstall': '중단된 제거를 완료하고 원본 게임 파일로 복원하시겠습니까?',
        }.get(check.get('mode'), '중단된 작업을 복구하시겠습니까?')
    elif check.get('status') == 'already-up-to-date':
        if '--existing-backup-root' not in arguments:
            messages.showinfo(TITLE, '이미 최신 한글패치가 설치되어 있습니다.')
            return
        summary = f"이미 최신 한글패치입니다. 설치 기록에 현재 경로를 저장하시겠습니까?\n\n기존 백업 {check['previous_backup_root']}"
    elif check['mode'] == 'uninstall':
        summary = (
            '한글패치를 제거하고 원본 파일로 복원하시겠습니까?\n\n'
            f"복원할 파일 {check['restore_files']}개 · 제거할 추가 파일 {check['remove_added_files']}개"
        )
    else:
        operation = '업데이트' if check['mode'] == 'update' else '설치'
        summary = f'한글패치 {operation}를 진행하시겠습니까?\n\n{backup_space_message(check)}'
        if check['mode'] == 'update':
            summary += (f"\n파일 변경 {check['changed_files']}개 · 추가 {check['added_files']}개"
                        f" · 삭제 {check['removed_files']}개")
        if check.get('backup_cleanup_pending'):
            summary += '\n미완성 백업을 정리한 뒤 여유 공간을 다시 확인합니다.'
    if not messages.askokcancel(TITLE, f'게임 폴더 {game}\n\n{summary}'):
        return

    console_message('한글패치 작업을 적용합니다.')
    result = run_patch(python, arguments, '--apply', script=script)
    outcomes = {
        'installed': '한글패치 설치를 마쳤습니다. Steam에서 게임을 실행해 주세요.',
        'updated': '한글패치 업데이트를 마쳤습니다. Steam에서 게임을 실행해 주세요.',
        'already-up-to-date': '이미 최신 한글패치가 설치되어 있습니다.',
        'rolled-back': '중단된 작업을 복구했습니다. 필요하면 설치 도우미를 다시 실행해 주세요.',
        'uninstalled': '한글패치 제거를 마쳤습니다.',
        'no-recovery-needed': '복구할 작업이 없습니다.',
    }
    if result.get('paths_relinked'):
        messages.showinfo(TITLE, '최신 패치를 유지하고 게임과 백업 위치를 설치 기록에 저장했습니다.')
    else:
        message = outcomes[result['status']]
        if result['status'] in ('installed', 'updated') and result.get('backup_root'):
            message += f"\n\n백업 저장 위치 {result['backup_root']}"
        messages.showinfo(TITLE, message)


def main():
    if os.name != 'nt' or sys.version_info < (3, 10):
        console_message('Windows와 Python 3.10 이상이 필요합니다.', error=True)
        return 1
    try:
        import tkinter
        from tkinter import filedialog, messagebox
    except ImportError:
        console_message('Python의 Tcl/Tk 구성 요소를 설치하거나 README의 PowerShell 명령을 사용해 주세요.', error=True)
        return 1
    window = tkinter.Tk()
    window.withdraw()
    try:
        install_with_dialogs(
            filedialog, messagebox, lambda game: choose_installed_action(window, game),
            lambda verify: show_loader_guide(window, filedialog, messagebox, verify),
        )
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        console_message(error, error=True)
        messagebox.showerror(TITLE, str(error))
        return 1
    finally:
        window.destroy()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
