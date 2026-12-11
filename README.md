# 데스로드 투 캐나다 한글패치 (비공식)

좀비 떼를 피해 달리면서 영어까지 읽으라니요! 스팀판 **Death Road to Canada**의 대사, 이벤트, 메뉴를 한국어로 옮겨 두었사와요. 설치 도구는 그대의 PC에 있는 영어판으로 한글 리소스를 만들고, 손을 대기 전에 게임 폴더를 통째로 백업한답니다.

**만든 이** wwaa1928, wwwwwwwoooo · 무단 재배포와 사칭은 금지랍니다. 자세한 내용은 [저작권](#저작권)을 보시와요.

[Windows 설치](#windows에서-설치하기) · [스팀덱·리눅스 설치](#스팀덱과-리눅스에서-깔기-실험적) · [한글패치 업데이트](#한글패치-업데이트) · [패치 제거](#6-삭제하는-법) · [문제 해결](#7-오류가-뜨면)

## 시작하기 전에

| 항목 | 지원 범위 |
| --- | --- |
| 한글패치 | v0.3.7 |
| 스팀 게임 빌드 | **UVULA `26825145`** · Windows판(`prog.exe`)은 **UVULA 핫픽스 `26930053`**도 지원한답니다. TRACHEA `24936165`는 [이전 패치](https://github.com/wwaa1928/DRTC-Korean-Patch/tree/bba45fd69301bbf9183fe4b00cbdcc4fceac937f)를 쓰시와요 |
| 운영체제 | Windows · 스팀덱과 리눅스에서 네이티브판 또는 Proton으로 실행하는 Windows판(실험적) |

스팀 정품의 순정 게임 파일과 **Python 3.10 이상**을 갖춰 주시와요. macOS와 GOG 등 다른 배포판은 지원 범위 밖이랍니다. 한글패치 v0.3.2~v0.3.6을 설치하셨다면 같은 게임 빌드에서 [한글패치 업데이트](#한글패치-업데이트)를 이용하시와요.

v0.3.7에서는 설치·업데이트·제거가 도중에 끊겼을 때 명령을 다시 실행해 복구할 수 있답니다. v0.3.5에서 추가한 무기 이름 81개와 뉴스 화면, Windows판 메뉴의 번역도 들어 있사와요.

## 패치와 모드 로더 받기

1. [GitHub의 최신 릴리스](https://github.com/wwaa1928/DRTC-Korean-Patch/releases/latest)를 여시와요. **Assets** 아래의 **DRTC-Korean-Patch-v버전.zip**을 받아 게임 폴더 바깥에 압축을 풀어 주시와요. 해당 ZIP이 없으면 **Source code (zip)**을 받으시면 된답니다. `install.py`가 보이는 곳이 **패치 폴더**랍니다.
2. [ハム님의 일본어 패치 배포 페이지](https://arkwright1.blog.fc2.com/blog-entry-1576.html)에서 **V204.2**를 받아 게임 폴더 바깥에 압축을 풀어 주시와요. 이미 받아 두신 **V204.0**과 **V202.0** 로더도 쓸 수 있답니다.
3. 일본어 패치 압축을 푼 곳에서 **`1.MOD LOADER` 폴더**를 찾으시와요. 그 안에 `dr2c-gadget.dll`과 `mods` 폴더가 나란히 보여야 마땅하답니다. 설치 명령의 `--loader-root`에는 이 폴더를 지정하시와요.

**`prog_Patch.exe`는 실행하지 마시와요.** 이름이 제법 그럴듯해도 게임 실행 파일을 다루는 일은 한글패치 설치 도구의 몫이랍니다. 로더도 해시를 검사하니 받은 그대로 두시와요.

## Windows에서 설치하기

아래 화면은 설치 도우미에 예시 경로와 용량을 넣어 캡처했사와요.

1. [Windows용 Python](https://www.python.org/downloads/windows/) 3.10 이상을 설치하고 게임을 완전히 종료하시와요.
2. 패치 폴더에서 **`Install-Windows.cmd`**를 여시와요. 탐색기가 확장자를 숨기면 **`Install-Windows`**로 보인답니다. Steam 게임 폴더가 맞으면 **예**, 다른 위치를 쓰려면 **아니요**를 누르시와요. 자동으로 찾지 못했다면 `prog.exe`가 들어 있는 폴더를 직접 고르시면 된답니다.

   ![자동으로 찾은 Steam 게임 폴더를 확인하는 화면](docs/screenshots/windows-game-folder.png)

3. 모드 로더가 처음이라면 **로더 받기**로 원본 배포 페이지를 열고 V204.2를 받아 압축을 푸시와요. **폴더 선택**에서 `dr2c-gadget.dll`과 `mods/`가 들어 있는 **`1.MOD LOADER`**를 고르시와요. 검증된 로더 위치는 새 패치 폴더에서도 기억한답니다. 첫 실행에서는 패치 폴더 안에 전용 Python 환경을 만들고 필요한 패키지를 설치하니 잠시 기다려 주시와요.

   ![로더 받기와 폴더 선택 버튼, 1.MOD LOADER 안의 파일을 보여주는 화면](docs/screenshots/windows-loader-folder.png)

4. 백업 위치와 필요한 공간을 확인하고 **확인**을 눌러 설치하시와요. 여유 공간이 부족하면 다른 드라이브나 폴더를 골라 다시 검사하실 수 있답니다.

   ![설치를 적용하기 전에 백업 위치와 여유 공간을 확인하는 화면](docs/screenshots/windows-install-confirm.png)

이미 패치를 설치하셨다면 도우미에서 **업데이트** 또는 **제거**를 선택하시와요. 업데이트할 때는 새 패치 폴더에서 도우미를 열어 주시와요.

### PowerShell에서 직접 설치하기

1. [Windows용 Python](https://www.python.org/downloads/windows/) 3.10 이상을 설치하시와요. 설치 화면에 **Add python.exe to PATH**가 보이면 체크해 두시와요.
2. 스팀 라이브러리에서 게임을 오른쪽 클릭하고 **관리 → 로컬 파일 보기**를 여시와요. `prog.exe`가 들어 있는 곳이 **게임 폴더**랍니다.
3. **게임을 완전히 종료**한 뒤, 탐색기에서 패치 폴더를 여시와요. 주소창에 `powershell`을 입력하고 Enter를 누르면 그 자리에서 명령창이 열린답니다.

처음 한 번은 필요한 패키지를 설치하시와요.

```powershell
python -m pip install -r requirements.txt
```

아래 예시의 게임과 로더 경로를 그대의 PC에 맞게 바꾸시와요. 탐색기에서 폴더를 오른쪽 클릭해 **경로로 복사**를 쓰면 편하답니다. 공백이 있는 경로는 큰따옴표로 감싸시와요. 긴 경로를 한 글자씩 받아쓰는 고행까지 치르실 필요는 없답니다.

```powershell
python install.py --game-root "C:\Program Files (x86)\Steam\steamapps\common\Death Road to Canada" --loader-root "C:\DRTC-Loader\1.MOD LOADER" --check
```

`--check`는 게임 파일을 변경하지 않고 설치와 백업에 필요한 공간을 검사한답니다. `"backup_space_sufficient": true`가 보이면 같은 명령의 마지막 **`--check`를 `--apply`로 바꿔** 다시 실행하시와요. `false`라면 [백업 공간을 확보](#백업-공간-확인하기)하시와요. `ERROR:`가 나오면 [문제 해결](#7-오류가-뜨면)을 보시와요.

설치를 마쳤다면 스팀에서 평소처럼 실행하시와요. 백업은 게임 폴더 옆의 `Death Road to Canada_KO_backup_날짜_시각` 폴더에 생긴답니다. 게임 전체를 복사할 여유 공간을 마련하고, 패치를 지울 때까지 백업도 간직해 두시와요. 위치를 직접 정하려면 설치 명령에 `--backup-root "새 폴더 경로"`를 추가하시와요. 아직 존재하지 않는 폴더여야 한답니다.

## 스팀덱과 리눅스에서 깔기 (실험적)

스팀덱에서는 전원 메뉴에서 **데스크톱 모드**로 전환하고 진행하시와요. Fedora에서는 기여자가 네이티브판의 한글 메뉴를 확인했사와요. 스팀덱과 Proton의 게임 실행 검증은 아직 제한적이랍니다.

1. 스팀에서 게임 **속성 → 호환성**을 열어 플레이할 버전을 선택하시와요.
   - **네이티브판**은 **특정 Steam Play 호환성 도구 강제 사용**을 끄고, 게임 폴더에 `prog-linux`가 내려받아졌는지 확인하시와요. Proton판에 한글패치를 설치해 두셨다면 [먼저 제거](#6-삭제하는-법)한 뒤 전환하시와요.
   - **Proton**은 같은 설정을 켜고 Proton을 선택하시와요. Windows판을 내려받으면 게임 폴더에 `prog.exe`가 생긴답니다. 설치와 플레이 중에는 Proton 설정을 유지하시와요.
   - 버전을 바꿨다면 **설치된 파일 → 게임 파일 무결성 검사**를 실행하시와요.
2. [패치와 로더 받기](#패치와-모드-로더-받기)를 따라 압축을 풀어 주시와요. 실행형 압축 파일이 리눅스에서 열리지 않으면 Windows에서 압축만 풀고 `1.MOD LOADER` 폴더를 옮겨 오시면 된답니다.
3. 게임을 끄고 패치 폴더에서 터미널을 여시와요. Dolphin에서는 **F4**를 누르면 된답니다. Python 3.10 이상과 `venv`가 필요하답니다. Debian/Ubuntu 계열에서 `venv`가 빠져 있다면 `sudo apt install python3-venv`로 설치하시와요.

```bash
python3 -m venv ~/drtc-venv
~/drtc-venv/bin/python -m pip install -r requirements.txt
```

게임 폴더는 스팀의 **관리 → 로컬 파일 보기**에서 확인하시와요. SD 카드나 Flatpak 스팀을 쓰신다면 여기서 확인한 실제 경로를 지정하시와요. Dolphin에서는 **Ctrl+L**로 열린 폴더의 경로를 복사할 수 있사와요.

게임과 로더 경로를 고친 뒤 설치 검사를 실행하시와요.

```bash
~/drtc-venv/bin/python install.py --game-root "스팀에서 확인한 게임 폴더" --loader-root "$HOME/DRTC-Loader/1.MOD LOADER" --check
```

`"backup_space_sufficient": true`가 보이면 **`--check`를 `--apply`로 바꿔** 다시 실행하시와요. Proton판은 스팀에서 평소처럼 실행하시고, 네이티브판은 아래 실행 옵션을 넣어 주시와요.

### 네이티브판 실행 옵션

설치 도구는 네이티브판에 필요한 [Frida Gadget 17.19.0](https://github.com/frida/frida/releases/download/17.19.0/frida-gadget-17.19.0-linux-x86_64.so.xz)의 해시를 검증한답니다. 이미 설치한 파일의 해시가 일치하면 그대로 쓰고, 필요할 때 내려받아 두지요. 파일을 따로 받았다면 검사와 설치 명령에 `--frida-gadget "받은 파일 경로"`를 함께 넣으시와요.

스팀에서 게임 **속성 → 일반 → 실행 옵션**에 아래 한 줄을 입력하시와요. 스팀덱은 설정을 마친 뒤 게임 모드로 돌아가셔도 좋사와요.

```bash
LD_PRELOAD="$LD_PRELOAD:\$ORIGIN/dr2c-gadget.so" %command%
```

## 한글패치 업데이트

게임을 완전히 끄고 **새 한글패치 폴더**에서 명령창을 여시와요. 설치할 때 쓰신 게임 폴더와 원본 로더 폴더를 지정하시와요. 네이티브판을 쓰시면서 Frida Gadget을 따로 받아 두셨다면 `--frida-gadget "받은 파일 경로"`도 넣으시면 된답니다.

Windows PowerShell

```powershell
python install.py --game-root "게임 폴더" --loader-root "로더 폴더" --update --apply
```

스팀덱·리눅스 터미널

```bash
~/drtc-venv/bin/python install.py --game-root "게임 폴더" --loader-root "로더 폴더" --update --apply
```

먼저 검사만 하시려면 **`--apply`를 `--check`로 바꾸시와요**. 결과의 `changed_files`, `added_files`, `removed_files`에서 바뀔 파일 수를 확인할 수 있답니다. `"status": "already-up-to-date"`는 적용할 변경이 없다는 뜻이와요. 이 경우 기존 설치 기록과 백업을 그대로 쓴답니다. Steam 빌드가 바뀌었거나 설치된 파일과 원본 백업의 해시가 맞지 않으면 도구가 멈춘답니다.

기존 백업은 그대로 간직하고, 게임 폴더 옆에 `게임 폴더_KO_update_backup_날짜_시각`을 새로 만든답니다. 다른 곳에 두려면 `--backup-root "새 폴더 경로"`를 지정하시와요. 업데이트 후 패치를 제거할 때는 새 백업에서 한글패치 적용 전의 파일을 되돌린답니다.

업데이트 도중 오류가 나면 업데이트 직전의 상태로 되돌린답니다. `Rollback incomplete`가 뜨거나 업데이트가 강제로 종료되었다면 [중단된 작업 복구](#중단된-작업-복구)를 보시와요.

게임 폴더에 남는 `.drtc_ko_update.lock`은 다음 설치·업데이트·제거에서 다시 쓰는 파일이랍니다. 도구가 실행 중일 때는 옮기지 마시와요.

### 백업 공간 확인하기

첫 설치와 업데이트에서 `--check` 결과의 `backup_required_bytes`는 백업의 예상 용량이고, `backup_free_bytes`는 백업 대상 드라이브의 현재 여유 공간이랍니다. `backup_space_sufficient`가 `false`라면 공간을 확보하거나 `--backup-root`로 다른 백업 위치를 지정하시와요. `--apply`는 복사 전에 공간을 다시 확인한답니다.

백업 폴더의 이름을 도구에 맡기려면 명령에 `--backup-parent "백업을 저장할 기존 폴더"`를 쓰시와요. Windows 도우미에서 다른 백업 위치를 고르는 경우에도 같은 방식이랍니다. 그 위치에서 복사가 중단됐다면 같은 상위 폴더를 다시 고르면 된답니다.

백업을 복사하던 중 강제로 종료됐다면 같은 설치 또는 업데이트 명령을 실행하시와요. `--backup-root`를 쓰셨다면 같은 경로를 지정하시와요. 기본 백업 위치를 쓰셨다면 게임 폴더 옆에 남은 이 게임의 미완성 백업을 찾아낸답니다. `--check`의 `"backup_cleanup_pending": true`는 미완성 임시 백업이 있다는 뜻이랍니다. `--apply`는 도구가 만든 임시 백업을 정리한 뒤 공간을 다시 확인하고 복사를 시작한답니다.

백업이 완성되고 게임 작업의 복구 기록을 남기기 전에 종료됐다면, 다시 검사해서 해시가 맞는 백업을 재사용한답니다. `"backup_reused": true`가 보이면 같은 명령으로 계속 진행하시와요. 지정한 백업이 현재 파일과 달라졌다면 새 `--backup-root`를 선택하시와요.

### 게임이나 백업 폴더를 옮겼다면

Windows 설치 도우미에서 **업데이트** 또는 **제거**를 고르면 게임이나 백업 위치가 바뀐 경우 기존 백업 폴더를 묻습니다. `installation_manifest.json` 파일과 `original` 폴더가 함께 있는 백업 폴더를 고르시와요. 패치가 이미 최신이라면 **업데이트**에서 경로 저장을 확인하면 새 백업 없이 설치 기록만 바뀐답니다.

명령줄에서는 새 게임 폴더를 `--game-root`에, 원본을 담은 기존 백업 폴더를 `--existing-backup-root`에 지정하시와요. 이 옵션은 업데이트와 제거에 쓸 수 있답니다. 업데이트에서 새로 만들 백업의 경로는 따로 `--backup-root`로 지정하시와요. 먼저 `--check`를 실행하면 새 위치의 설치 ID와 파일 해시를 확인할 수 있답니다.

설치·업데이트·제거가 중단되었다면 복구를 마친 뒤 폴더를 옮기시와요.

### 중단된 작업 복구

게임과 설치 도구를 닫은 뒤 아래 명령으로 중단된 설치·업데이트·제거 작업을 확인하시와요. 복구에는 Python 3.10 이상이 필요하답니다. 스팀덱·리눅스에서는 `python3`도 쓸 수 있사와요.

```powershell
python install.py --game-root "게임 폴더" --recover --check
```

`"status": "recovery-pending"`이 보이면 `--check`를 `--apply`로 바꾸시와요. 설치·업데이트는 이전 상태로 돌아가고, 제거는 원본 복원을 마친답니다. `"status": "rolled-back"`이 나온 뒤 다시 설치·업데이트할 때 이미 완성된 백업의 경로를 직접 지정하셨다면 새 경로를 쓰시와요. `"status": "no-recovery-needed"`가 나오고 백업을 복사하던 중 종료됐다면 [같은 경로로 다시 시도](#백업-공간-확인하기)하시와요.

업데이트 복구 검사에서 `Update recovery refused because files changed outside the patch`가 뜨면 표시된 파일이 중단 이후에 바뀐 경우랍니다. 변경 파일, 설치 기록, 백업을 간직하고 어떤 작업으로 파일이 바뀌었는지 확인하시와요.

## 6. 삭제하는 법

영어판으로 돌아가시겠다니 조금 섭섭하지만, 돌아가는 길도 챙겨 두었사와요. 게임을 끄고 패치 폴더를 여시와요. 스팀덱·리눅스에서 Proton판을 쓰셨다면 **Proton을 해제하기 전에** 제거를 마쳐 주시와요.

Windows에서는 **`Install-Windows.cmd` → 제거**를 선택하고, 복원할 파일과 제거할 파일의 수를 확인하시면 된답니다.

![이미 설치된 게임에서 업데이트 또는 제거를 고르는 화면](docs/screenshots/windows-patch-actions.png)

Windows PowerShell에서 직접 제거하기

```powershell
python uninstall.py --game-root "게임 폴더" --check
```

스팀덱·리눅스 터미널

```bash
~/drtc-venv/bin/python uninstall.py --game-root "게임 폴더" --check
```

`"mode": "uninstall"`이 보이면 마지막 **`--check`를 `--apply`로 바꿔** 실행하시와요. 설치 도구가 바꾼 파일은 백업에서 복구하고, 추가한 파일은 제거한답니다. 백업을 지우려면 영어판이 정상으로 실행되는 것부터 확인하시와요.

네이티브판에서는 스팀 실행 옵션에 추가했던 [한글패치 실행 옵션](#네이티브판-실행-옵션)도 지우시와요.

제거가 중단됐다면 **설치 기록과 백업을 보관**한 뒤 [중단된 작업 복구](#중단된-작업-복구)를 따라 주시와요. 패치 파일이 바뀌었거나 백업 검증에 실패하면 제거 도구가 멈춘답니다.

## 7. 오류가 뜨면

### Steam 업데이트 후 갑자기 영어로 나온다면

잘 나오던 한글이 온데간데없어졌다니요! Windows판, Proton판, 리눅스 네이티브판 모두 게임을 켤 때 확인 가능한 Steam 빌드 번호와 실행 파일·주요 원본 스크립트의 해시를 검사한답니다. 지원 기준과 다른 빌드나 파일을 발견하면 한글 로더를 건너뛴답니다. 게임 폴더에 **`drtc-ko-startup.log`**가 남아 있다면 거기서 사정을 확인하시와요.

지원하는 빌드용 패치를 받은 뒤 [기존 패치를 제거](#6-삭제하는-법)하고 다시 설치하시와요. Steam이 백업과 같은 원본으로 되돌린 파일은 제거 도구가 그대로 둔답니다. Steam이 `prog.exe`를 다른 빌드로 바꾸어 제거 검사에서 멈췄다면 아래 복구 순서를 따르시와요.

### 게임이 업데이트됐거나 Proton을 먼저 해제해 제거가 멈춘다면

1. Proton판에 패치를 설치한 뒤 Proton을 해제하셨다면, 다시 Proton을 강제해 Windows판을 받아 두시와요. 네이티브판에서는 스팀에 추가했던 [한글패치 실행 옵션](#네이티브판-실행-옵션)을 지우시와요.
2. 스팀에서 **속성 → 설치된 파일 → 게임 파일 무결성 검사**를 실행해 원본 파일을 복구하시와요.
3. 아래 항목 중 기존 한글패치가 추가한 파일만 정리하시와요. 다른 모드도 쓰는 항목이라면 손대기 전에 백업의 `original/` 폴더를 확인하시와요.
   - Windows판의 `dr2c-gadget.dll` 또는 네이티브판의 `dr2c-gadget.so`와 공통 설정 파일 `dr2c-gadget.config`
   - `mods/DRTC_KO/`, `mods/dr2c-mod-loader/`
   - `.drtc_ko_install.json` (Dolphin에서는 **Ctrl+H**로 숨김 파일을 표시하시와요)
   - 필요 없어진 한글패치 실행 로그 `drtc-ko-startup.log`
4. 게임이 정상 실행되는지 확인할 때까지 백업은 간직하시와요. 현재 Steam 빌드에 맞는 패치를 받으셨다면 그대의 운영체제에 맞는 설치 검사부터 다시 진행하시와요.

### 설치·제거 오류 문구

| 오류 | 확인할 것 |
| --- | --- |
| `python`을 찾을 수 없거나 Microsoft Store가 열림 | Python 설치와 PATH 설정을 확인하시와요. Windows에서 `py --version`이 실행된다면 명령어의 `python` 대신 `py`를 쓰시면 된답니다. |
| `No module named 'polib'` 또는 `No module named 'PIL'` | 설치 명령에 쓸 Python으로 `-m pip install -r requirements.txt`를 다시 실행하시와요. |
| `The target game is running` / `A prog.exe is running ... cannot be verified` | 게임을 완전히 종료하시와요. 어느 프로세스인지 확인할 수 없다는 오류가 나면 스팀에서 실행 중인 다른 게임도 종료하시와요. |
| `Game root must be the folder containing prog.exe or prog-linux` | Windows·Proton판의 `prog.exe` 또는 네이티브판의 `prog-linux`가 바로 들어 있는 경로인지 확인하시와요. |
| `Unsupported prog.exe SHA-256` / `Unsupported prog-linux SHA-256` / `Unsupported/modified English script` | 스팀에서 게임 파일 무결성 검사를 실행하고 지원 빌드인지 확인하시와요. |
| `Steam build mismatch` | 오류에 표시된 설치 빌드를 지원하는 한글패치를 받으시와요. |
| `urlopen error` / `HTTP Error` / `Frida gadget SHA-256 mismatch` | 네이티브판에 필요한 파일을 받지 못했거나 해시가 다르답니다. [실행 옵션 안내](#네이티브판-실행-옵션)의 Frida Gadget 파일을 받아 `--frida-gadget`으로 지정하시와요. |
| `Loader SHA-256 mismatch or missing file` | V204.2, V204.0 또는 V202.0의 원본 `1.MOD LOADER` 폴더인지 확인하시와요. |
| `Download the loader into a separate folder outside the game` | 로더 폴더를 게임 폴더 바깥으로 옮기시와요. |
| `An installation record already exists; use --update` | 같은 Steam 빌드에서 [한글패치 업데이트](#한글패치-업데이트)를 실행하시와요. |
| `An operation lock already exists` | 다른 설치·업데이트·제거 작업이 끝날 때까지 기다리시와요. v0.3.6으로 업데이트하던 중 강제로 종료됐다면, 게임과 설치 도구가 모두 종료된 것을 확인한 뒤 `.drtc_ko_install.lock`만 게임 폴더 밖으로 옮기고 새 버전으로 업데이트 명령을 다시 실행하시와요. 백업과 `.drtc_ko_update.json`은 간직하시와요. |
| `Insufficient backup space` | 백업 대상 드라이브의 공간을 확보하거나 `--backup-root`로 다른 드라이브에 새 백업 위치를 지정하시와요. |
| `Backup root must be a new, nonexistent folder` | `--backup-root`를 아직 존재하지 않는 경로로 바꾸시와요. |
| `No Korean patch installation record` | 제거 명령이 실제 패치를 설치했던 게임 폴더를 가리키는지 확인하시와요. |
| `This installer requires Windows or Linux` | 위의 [지원 범위](#시작하기-전에)를 확인하시와요. |

여기서도 답을 찾지 못하셨다면 [Issues](https://github.com/wwaa1928/DRTC-Korean-Patch/issues)에 게임 빌드와 운영체제, 개인 경로를 가린 오류 줄을 남겨 주시와요. 본 영애도 오류 줄 하나 없이 범인을 짚어 내기는 어렵답니다.

## 8. 알려진 문제

- 내부 판정에 쓰는 일부 이름이나 특성은 영어로 남고, 이름이 무작위로 들어가는 문장에는 `은(는)` 같은 조사가 보일 수 있답니다.
- 네이티브판은 원문이 다른 특성 문장 10개가 영어로 남는답니다.
- 한글 캐릭터 이름 입력과 처음부터 엔딩까지의 플레이는 아직 충분히 검증하지 못했사와요.
- 오역을 발견하셨다면 어느 장면에서 나온 문장인지도 적어 주시와요. 게임 파일, 백업, 로더 배포본, 로컬 경로가 담긴 설치 기록은 첨부하지 마시와요.

<details>
<summary><b>번역에 기여하거나 도구를 테스트하고 싶으시다면</b></summary>

### 번역 파일

- `translations/001.po`~`034.po`는 게임 대사·이벤트·메뉴, `translations/native-ko.po`는 로더 UI 번역이랍니다.
- `translations/character-names.po`에는 캐릭터 이름, `translations/random-names/`에는 무작위로 뽑히는 이름의 한글 표기가 들어 있답니다.
- 타이틀과 제작진·감사 명단, 엔딩 크레딧의 회사명과 제작자 이름은 원문 표기를 따른답니다. 개발이나 음악처럼 역할을 알리는 문구는 한글로 표시한답니다.
- `msgctxt`는 게임 안의 파일 경로랍니다. 비어 있거나 `fuzzy`인 번역은 영어로 표시되며, `<EMPTY>`는 빈 문자열이 된답니다.
- 로더 UI 키는 원문을 유지한답니다. 일부 이벤트에서는 기존 세이브의 영문 이름과 새 한글 이름을 모두 인식한답니다. 빌드에서 자리표시자, 제어문자, 줄바꿈, 조사 조각, 폰트에 없는 글자도 검사한답니다.

### 회귀 테스트

저장소 폴더에서 실행하시와요. 시작 검사 테스트를 돌리려면 Node.js도 필요하답니다. GitHub Actions에서는 두 테스트를 Windows와 Linux에서 실행한답니다.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
node --test tests/startup_guard.test.cjs
```

### 설치 없이 한글 모드 만들기

게임·로더·패치 폴더와 겹치지 않는 새 폴더나 빈 폴더를 출력 경로로 지정하시와요.

```powershell
python build_ko.py --game-root "<게임 폴더>" --loader-root "<로더 폴더>" --output "<생성 폴더>"
```

설치 도구는 영어 `.df`의 해시를 검사해 그대의 PC에서 한글 리소스를 생성한 뒤 `mods/DRTC_KO/`에 설치한답니다. 원본 `deathforth/` 스크립트는 보존한답니다. 로더 배포본에서 해시를 확인한 파일 8개를 사용하며, 기존 `SDL2_mixer.dll` 프록시 방식과는 호환되지 않는답니다. 생성한 `.df`와 게임 실행 파일은 공개 저장소에 올리지 마시와요.

### 폰트

`fonts/hangul_12x12.png`는 Galmuri11로 만든 한글 오버레이랍니다. 설치할 때 로더 폰트의 한글 칸(U+AC00–D7A3, U+3131–318E)에 합쳐진답니다. 오버레이를 다시 만들고 싶으시다면 아래 명령을 실행하시와요.

```powershell
python make_hangul_atlas.py --bdf fonts/Galmuri11.bdf --output "<새 오버레이 PNG>"
```

</details>

---

## 저작권

이 한글패치는 **wwaa1928**, **wwwwwwwoooo**가 손수 번역하고 만들었답니다. 2026년 10월 5일 이 저장소에 처음 공개했으며, 그 뒤의 작업도 커밋 기록에 날짜와 함께 남아 있답니다. 남의 수고에 이름표만 바꿔 달 생각이라면 그 기록부터 살피시와요. 본 영애가 그런 뻔뻔함까지 너그러이 받아 줄 것으로 기대하지는 마시와요.

**Copyright © 2026 wwaa1928, wwwwwwwoooo. All rights reserved.**

- 한글 번역문(`translations/`), 설치·빌드 도구, 이 README의 저작권은 위의 만든 이들에게 있사와요
- 내려받아 그대의 게임에 설치해 쓰시는 것은 얼마든지 자유랍니다. 즐겁게 써 주신다면 만든 보람도 있사와요
- 만든 이의 허락 없이 해서는 **아니 되는 일**은 다음과 같답니다
  - 이 패치를 **자기가 만들었다고 내세우지 마시와요.** 번역문을 조금 고치거나 이름만 바꿔 내놓아도 사칭이랍니다
  - 패치 파일이나 번역문을 다른 곳(카페, 블로그, 커뮤니티, 디스코드, 자료실 등)에 **다시 올리지 마시와요.** 소개하실 때는 이 저장소 링크만 걸어 주시와요
  - 이 패치를 고친 것을 따로 배포하지 마시와요
  - 판매하거나 유료 콘텐츠에 끼워 팔지 마시와요
- 고칠 곳이 보여 GitHub에서 포크해 PR을 보내 주시는 것은 언제든 환영이랍니다. 함께 다듬자는 손길이라면 기꺼이 맞잡겠사와요
- 위 사항을 어기면 해당 사이트에 신고하는 등 조치를 취하겠사와요. 번역의 빈틈은 고치면 그만이지만, 남의 수고를 가로채는 일까지 눈감아 드릴 생각은 없답니다
- **Death Road to Canada**의 대사, 그림, 음악, 이름과 로고 등 게임에 관한 권리는 원 저작권자이신 **Rocketcat Games**와 **Madgarden**께 있사와요. 이 저장소에는 게임 파일이 한 조각도 들어 있지 않으며, 번역 파일의 영어 `msgid`는 그대 컴퓨터의 게임에서 해당 문장을 찾아내기 위한 표시일 뿐이랍니다
- 게임 파일, 백업, 모드 로더 배포본, 생성된 `.df` 파일은 어떤 경우에도 다른 곳에 올려서는 아니 되는 것이와요
- 폰트, 로더, 라이브러리처럼 다른 분들이 만드신 것은 위 저작권에 포함되지 않으며 각자의 라이선스를 따른답니다. 그분들의 수고까지 제 몫인 양 내세울 수는 없사와요. 아래 크레딧과 `THIRD_PARTY_NOTICES.md`를 살펴보시와요

## 크레딧 / 라이선스

- 번역과 도구: **wwaa1928**, **wwwwwwwoooo**
- [Galmuri / quiple](https://github.com/quiple/galmuri): 한글 폰트랍니다. SIL OFL 1.1 원문은 `licenses/Galmuri-OFL.txt`에 있사와요
- [sevenshape / dr2c-mod-loader](https://github.com/sevenshape/dr2c-mod-loader): 다국어 표시와 resources-only 모드 방식의 바탕이랍니다. ISC 고지는 `licenses/sevenshape-ISC.txt`에 있사와요. 로더 배포본은 각자 받아 주시와요
- [ハム님 일본어 패치](https://arkwright1.blog.fc2.com/blog-entry-1576.html) V204.0과 V202.0의 로더 구조를 참고했사와요. UVULA 이벤트와 캐릭터 대사는 V204.0 심플판으로 문맥을 확인했답니다
- [Frida](https://frida.re/): 로더가 쓰는 후킹 기반이랍니다. Frida 바이너리는 여기에 포함되지 않사와요. 라이선스는 [원 프로젝트](https://github.com/frida/frida/blob/main/COPYING)에서 확인하시와요
- [pefile / Ero Carrera](https://github.com/erocarrera/pefile): 실행 파일 패치에 쓰인답니다. 고지는 `vendor/pefile-LICENSE.txt`에 있사와요

다른 분들의 이름과 공개 연락처는 원래 라이선스 고지의 일부이므로 그대로 두었답니다. 자세한 내용은 `THIRD_PARTY_NOTICES.md`를 살펴보시와요.

## 주의

Rocketcat Games, Madgarden과는 아무 관계 없는 비공식 팬패치랍니다. 게임은 꼭 정당하게 구입하시와요. 말투만 우아하다고 품위까지 따라오는 것은 아니랍니다.
사용하다 생기는 문제는 그대의 책임이랍니다. 권리자께서 내려 달라고 하시면 즉시 내리겠사와요.
제보는 Issues로 해 주시와요. 다만 게임 스크립트 전체나 실행 파일, 백업, 그대의 경로가 찍힌 로그는 첨부하지 마시와요. 필요한 오류 줄만, 개인 정보는 가려서 챙겨 주시면 된답니다.
