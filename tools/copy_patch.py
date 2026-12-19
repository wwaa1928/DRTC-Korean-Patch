"""Export a personal Windows overlay without writing to the game."""
from pathlib import Path
import shutil
import tempfile

from . import installer_common as common
from .release_install import prepare_payload


def export(game, loader, parent):
    game = common.game_root(game)
    parent = Path(parent).resolve(strict=True)
    if parent.is_relative_to(game) or parent.is_relative_to(Path(loader).resolve()):
        raise ValueError('게임 및 로더와 별도의 출력 폴더를 선택해 주세요.')
    if not (game / 'prog.exe').is_file():
        raise ValueError('Windows판 prog.exe가 필요합니다.')
    with tempfile.TemporaryDirectory(dir=parent) as temp:
        payload = Path(temp) / 'payload'
        payload.mkdir()
        prepare_payload(game, loader, payload)
        _, _, _, manifest, _, _, _, patched = common.preflight(game, payload)
        folder = Path(temp) / 'Copy'
        folder.mkdir()
        for item in manifest['files']:
            dest = common.target(folder, item['target'])
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(common.target(payload, item['source']), dest)
            if common.file_sha(dest) != item['sha256']:
                raise ValueError(f'복사 오류: {dest.name}')
        exe = folder / 'prog.exe'
        exe.write_bytes(patched)
        if common.file_sha(exe) != common.PATCHED_EXE:
            raise ValueError('prog.exe 검증 실패')
        result = parent / ('DRTC-KO-' + manifest['game_build'])
        if result.exists():
            raise FileExistsError(f'기존 폴더를 옮긴 뒤 다시 시도하세요.\n{result}')
        folder.rename(result)
        return result


if __name__ == '__main__':
    import sys
    print(export(*map(Path, sys.argv[1:])))
