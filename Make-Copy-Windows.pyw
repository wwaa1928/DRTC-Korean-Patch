"""Double-click to prepare a personal copy of the Windows patch."""
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from tools import windows_installer as ui


def generate(game, loader, parent):
    command = [sys.executable, '-X', 'utf8', '-c',
               'from tools.windows_installer import patch_python; print(patch_python())']
    for step in range(2):
        result = subprocess.run(command, cwd=ui.ROOT, creationflags=subprocess.CREATE_NO_WINDOW,
                                capture_output=True, encoding='utf-8', errors='replace')
        if result.returncode:
            raise RuntimeError((result.stderr or result.stdout)[-1200:])
        path = Path(result.stdout.strip().splitlines()[-1])
        command = [str(path), '-X', 'utf8', '-m', 'tools.copy_patch', game, loader, parent]
    return path


def main():
    root = tk.Tk()
    root.withdraw()
    try:
        game = ui.choose_game(filedialog, messagebox)
        if not game:
            return
        loader = ui.choose_loader(game, lambda verify: ui.show_loader_guide(
            root, filedialog, messagebox, verify))
        if not loader:
            return
        parent = filedialog.askdirectory(title='복사용 파일을 저장할 위치 선택 (게임 폴더 밖)', mustexist=True)
        if not parent:
            return
        root.title('DRTC 한글패치')
        ttk.Label(root, text='복사용 파일을 만들고 있습니다. 몇 분 걸릴 수 있습니다.', padding=20).pack()
        root.deiconify()
        root.update()
        import concurrent.futures
        pool = concurrent.futures.ThreadPoolExecutor(1)
        job = pool.submit(generate, game, loader, parent)
        root.protocol('WM_DELETE_WINDOW', lambda: None)
        while not job.done():
            root.after(150, root.quit)
            root.mainloop()
        pool.shutdown()
        output = job.result()
        root.withdraw()
        messagebox.showinfo(ui.TITLE, f'{output}\n\n게임을 종료하고 순정 게임 폴더를 통째로 백업하세요. '
                            '열리는 폴더 안의 항목을 모두 복사해 prog.exe가 있는 폴더에 붙여넣으세요. '
                            '자동 백업과 자동 제거는 지원하지 않습니다. 재배포하지 마세요.')
        os.startfile(output)
    except Exception as error:
        messagebox.showerror(ui.TITLE, str(error))
    finally:
        root.destroy()


if __name__ == '__main__':
    main()
