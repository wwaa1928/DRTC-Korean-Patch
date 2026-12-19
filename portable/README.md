# 데스로드 투 캐나다 한국어 포터블 실험판

Windows 10·11 x64용입니다. Steam 영어판 UVULA 26825145와 26930053을 대상으로 만들었으며, 실제 게임 플레이 검증 전입니다.

1. Steam을 켜고 게임은 종료해 주세요. 기존 한글패치가 있으면 기존 도구로 먼저 제거하세요.
2. Steam 게임 관리에서 로컬 파일 보기를 누른 뒤 그곳에 압축을 푸세요. prog.exe 옆에 DRTC-KO 폴더와 한국어로 실행.cmd가 있어야 합니다. 기존 파일을 덮어쓰라는 안내가 뜨면 중단하세요.
3. 플레이할 때마다 한국어로 실행.cmd를 두 번 누르세요. 준비 중에는 잠시 기다리고 게임이 종료될 때까지 콘솔 창을 열어 두세요. Steam 기본 버튼은 영어판을 실행합니다.

게임 파일을 변경하지 않습니다. 실행할 때마다 원본 해시를 확인하고 임시 번역 파일을 만듭니다. Frida로 이번에 시작한 게임에서만 글꼴과 대사 표시를 바꿉니다. 보안 제품이 실행을 차단하면 보호 기능을 끄지 말고 사용을 중단하세요. 게임이 Steam을 통해 다시 시작되면 영어판으로 열릴 수 있습니다.

제거하려면 게임을 종료한 뒤 DRTC-KO 폴더, 한국어로 실행.cmd, 먼저 읽어주세요.txt만 지우세요. 비정상 종료 후 남은 run- 폴더에도 게임에서 생성한 대사가 들어 있으므로 공유하지 마세요.

## 출처와 고지

번역은 wwaa1928, wwwwwwwoooo의 작업입니다. DRTC-KO/README.md의 저작권 안내를 참조하세요. 해당 문서의 설치기 사용법은 이 포터블 버전에 적용되지 않습니다.
한국어 실행부는 공개된 sevenshape의 Windows 표시 코드와 언어 데이터를 일부 수정해 사용합니다. 일본어 배포본은 들어 있지 않습니다. 글꼴은 Fusion Pixel과 Galmuri11을 조합했습니다. 고지는 licenses, vendor, runtime 안에 포함되어 있습니다.
https://github.com/sevenshape/dr2c-mod-loader/tree/e476cad8d8f65caa765adf289c99a16dee679841
https://github.com/frida/frida-python/tree/17.19.0
https://github.com/frida/frida/tree/17.19.0

## 개발용 빌드 방법

저장소 루트에서 Python, Pillow, polib, Node.js, Git을 사용합니다. 아래 과정은 플레이어에게 필요하지 않습니다.

    git clone https://github.com/sevenshape/dr2c-mod-loader.git ../study
    git -C ../study checkout e476cad8d8f65caa765adf289c99a16dee679841
    python -m pip download --no-deps --python-version 312 --platform win_amd64 --only-binary=:all: -d ../wheels frida==17.19.0 Pillow==11.3.0 polib==1.2.0
    curl -fL https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip -o ../wheels/python.zip
    python portable/package.py ../study ../wheels ../DRTC-KO-Portable-preview.zip

Windows에서 별도 테스트용 게임 사본으로 첫 화면, 새 게임, 대사, 한글 이름, 종료 후 재실행, Steam 기본 실행, 원본 해시 보존을 확인한 뒤 배포 여부를 결정하세요.
