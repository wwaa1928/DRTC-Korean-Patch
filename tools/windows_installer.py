"""Windows folder picker and confirmation for the existing patch CLI."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import venv

from .installer_common import STATE_FILE, TRANSACTION_FILE, UPDATE_FILE


ROOT = Path(__file__).resolve().parent.parent
TITLE = '데스로드 투 캐나다 한글패치'
DEFAULT_GAME_FOLDER = 'Death Road to Canada'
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
    folder = dialogs.askdirectory(title='prog.exe가 들어 있는 Steam 게임 폴더 선택',
                                  initialdir=str(games[0]) if games else str(Path.home()))
    if not folder:
        return None
    game = Path(folder)
    if not (game / 'prog.exe').is_file():
        raise ValueError('선택한 폴더에 prog.exe가 없습니다. Steam에서 관리 → 로컬 파일 보기를 확인해 주세요.')
    return game


def loader_folder(folder):
    for candidate in (folder, folder / '1.MOD LOADER'):
        if (candidate / 'dr2c-gadget.dll').is_file() and (candidate / 'mods').is_dir():
            return candidate
    raise ValueError('로더를 압축 해제한 뒤 dr2c-gadget.dll과 mods 폴더가 들어 있는 1.MOD LOADER를 선택해 주세요.')


def console_message(message, *, error=False):
    stream = sys.stderr if error else sys.stdout
    text = str(message)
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


def run_patch(python, arguments, flag):
    command = [str(python), '-X', 'utf8', str(ROOT / 'install.py'), *arguments, flag]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, encoding='utf-8', errors='replace')
    if result.stdout:
        console_message(result.stdout.rstrip())
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or '한글패치 명령이 중단됐습니다.')
    return json.loads(result.stdout)


def install_with_dialogs(dialogs, messages):
    game = choose_game(dialogs, messages)
    if game is None:
        return
    arguments = ['--game-root', str(game)]
    if any((game / name).is_file() for name in (TRANSACTION_FILE, UPDATE_FILE)):
        python = Path(sys.executable)
        arguments.append('--recover')
    else:
        folder = dialogs.askdirectory(title='압축을 푼 모드 로더의 1.MOD LOADER 폴더 선택')
        if not folder:
            return
        arguments.extend(['--loader-root', str(loader_folder(Path(folder)))])
        if (game / STATE_FILE).is_file():
            arguments.append('--update')
        python = patch_python()

    console_message('게임 파일과 백업 공간을 검사합니다.')
    check = run_patch(python, arguments, '--check')
    if check.get('status') == 'already-up-to-date':
        messages.showinfo(TITLE, '이미 최신 한글패치가 설치되어 있습니다.')
        return
    if check.get('status') == 'no-recovery-needed':
        messages.showinfo(TITLE, '복구할 작업이 없습니다. 설치 도우미를 다시 실행해 주세요.')
        return
    if check.get('status') == 'recovery-pending':
        summary = '중단된 작업을 복구하시겠습니까?'
    else:
        required = check['backup_required_bytes'] / (1024 ** 2)
        free = check['backup_free_bytes'] / (1024 ** 2)
        details = f'백업에 필요한 공간 {required:,.0f} MiB · 여유 공간 {free:,.0f} MiB'
        if not check['backup_space_sufficient'] and not check.get('backup_cleanup_pending'):
            raise ValueError(f'백업 공간이 부족합니다.\n{details}\n공간을 확보한 뒤 다시 실행해 주세요.')
        operation = '업데이트' if check['mode'] == 'update' else '설치'
        summary = f'한글패치 {operation}를 진행하시겠습니까?\n\n{details}'
    if not messages.askokcancel(TITLE, summary):
        return

    console_message('한글패치 작업을 적용합니다.')
    result = run_patch(python, arguments, '--apply')
    outcomes = {
        'installed': '한글패치 설치를 마쳤습니다. Steam에서 게임을 실행해 주세요.',
        'updated': '한글패치 업데이트를 마쳤습니다. Steam에서 게임을 실행해 주세요.',
        'already-up-to-date': '이미 최신 한글패치가 설치되어 있습니다.',
        'rolled-back': '중단된 작업을 복구했습니다. 필요하면 설치 도우미를 다시 실행해 주세요.',
        'uninstalled': '한글패치 제거를 마쳤습니다.',
        'no-recovery-needed': '복구할 작업이 없습니다.',
    }
    messages.showinfo(TITLE, outcomes[result['status']])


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
        install_with_dialogs(filedialog, messagebox)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        console_message(error, error=True)
        messagebox.showerror(TITLE, str(error))
        return 1
    finally:
        window.destroy()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
