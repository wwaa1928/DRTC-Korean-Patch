"""Play one verified Windows DRTC copy with a temporary Korean overlay."""
from pathlib import Path
import shutil
import tempfile
import threading

import build_ko
from tools import installer_common as common

HOME = Path(__file__).resolve().parent


def check_game(game):
    exe = common.target(game, 'prog.exe')
    if not exe.is_file():
        raise ValueError('prog.exe가 있는 게임 폴더에 압축을 풀어 주세요.')
    for marker in (common.STATE_FILE, common.TRANSACTION_FILE, common.UPDATE_FILE,
                   common.LOCK_FILE, common.UPDATE_GUARD_FILE, 'dr2c-gadget.dll', 'mods/DRTC_KO'):
        if common.target(game, marker).exists():
            raise ValueError('기존 패치가 감지됐어요. 기존 설치 도구로 먼저 제거해 주세요.')
    if common.file_sha(exe) != common.ORIGINAL_EXE:
        raise ValueError('지원하는 Steam UVULA 영어판 실행 파일이 필요합니다.')
    common.assert_not_running(game)
    return exe


def prepare(game, dest):
    po = HOME / 'translations'
    with tempfile.TemporaryDirectory(prefix='drtc-build-') as tmp:
        out = Path(tmp) / 'ko'
        record = build_ko.build(
            game, None, HOME / 'data/expected_source.json',
            [po / f'{i:03}.po' for i in range(1, 35)],
            HOME / 'atlas.png', HOME / 'english.json', out,
            native_po=po / 'native-ko.po', character_names_po=po / 'character-names.po')
        common.validate_steam_build(game, record['game_build'])
        assets = dest / 'assets'
        shutil.copytree(out / 'assets', assets)
    shutil.copyfile(HOME / 'padded.png', assets / 'font_ucs2_12x12_padded.png')
    data = assets / 'dr2c'
    names, _ = build_ko.random_name_overlays(game, po / 'random-names')
    for rel, (content, _, _) in names.items():
        path = common.target(data, rel)
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(content)
    return [p.relative_to(data).as_posix() for p in data.rglob('*') if p.is_file()]


def play():
    import frida
    game = HOME.parent
    check_game(game)
    print('한글 대사와 글꼴을 준비하고 있어요.', flush=True)
    with tempfile.TemporaryDirectory(dir=HOME, prefix='run-') as tmp:
        folder = Path(tmp)
        resources = prepare(game, folder)
        renderer = (HOME / 'renderer.js').read_text('utf-8')
        device = frida.get_local_device()
        stopped = threading.Event()
        pid = device.spawn(str(check_game(game)), cwd=str(game))
        try:
            session = device.attach(pid)
            session.on('detached', lambda *_: stopped.set())
            script = session.create_script(renderer, name='drtc-korean')
            script.on('message', lambda message, _: print(message, flush=True))
            script.set_log_handler(lambda level, line: print(line) if level == 'error' else None)
            script.load()
            if script.exports_sync.start(folder.relative_to(game).as_posix(), resources) != 'ko':
                raise RuntimeError('한글 표시 초기화 실패')
            device.resume(pid)
        except BaseException:
            if not stopped.is_set():
                device.kill(pid)
            raise
        print('한국어로 실행 중입니다. 게임을 종료할 때까지 이 창을 열어 두세요.', flush=True)
        stopped.wait()


if __name__ == '__main__':
    play()
