# 간편 설치판 빌드 기록

이 문서는 배포판 제작용입니다. 플레이어는 [설치 안내](README-KO.txt)만 보시면 됩니다.

## 구성

- Steam Windows 26930053 순정판을 기준으로 한 실험판입니다. SDL 2.32.10을 수정해 게임이 SDL_Init을 호출하면 한글 리소스를 준비합니다. 실행 파일은 그대로 둡니다.
- 원본과 대상 SHA-256, 바이트 위치, 번역문을 담습니다. 게임을 시작할 때 원본을 확인하고 mods 안에 번역 파일을 생성합니다. 일치하지 않는 파일은 사용하지 않습니다.
- 지원하는 실행 파일을 검증한 뒤 UVULA용 프로필을 선택합니다. 시작 시점에 따라 게임이 반환하는 빌드 문자열이 달라질 수 있습니다. 입력기 처리는 SDL에 맡기며 외부 스크립트 모드를 검색하지 않습니다.
- 최초 로드가 15초를 넘으면 SDL은 대기를 끝냅니다. 게임 디렉터리에 쓰기 권한이 필요합니다. 다른 모드, Steam Deck, 다른 빌드는 검증하지 않았습니다.

## 제작 환경

작업 디렉터리 아래에 저장소, SDL, upstream을 형제 폴더로 두세요. 아래 Python 명령은 저장소 루트에서 실행합니다. 스테이징 디렉터리는 매번 새로 만드세요.

1. [SDL](https://github.com/libsdl-org/SDL/tree/release-2.32.10) 5d249570393f7a37e037abf22cd6012a4cc56a71의 src/SDL.c에서 SDL_Init 정의 직전에 localization.h 내용을 추가하고 함수 맨 앞에서 DRTC_InitKorean()을 호출합니다. CMake, Ninja, llvm-mingw 20261215 UCRT i686을 사용합니다. SDL_SHARED와 SDL_LIBC는 ON, SDL_STATIC과 SDL_TEST는 OFF로 설정하고 Release로 빌드합니다. -ffile-prefix-map으로 SDL 소스 경로를 SDL로 치환하고 llvm-strip --strip-all을 적용한 결과를 ../b/SDL2.dll로 준비합니다.
2. [dr2c-mod-loader](https://github.com/sevenshape/dr2c-mod-loader/tree/e476cad8d8f65caa765adf289c99a16dee679841)를 upstream에 체크아웃합니다. 그곳에서 npm ci --ignore-scripts, npm install --ignore-scripts --no-save frida-compile@16.4.2 esbuild@0.28.2를 실행하고 pack.cjs를 복사해 node pack.cjs로 번들과 의존성 목록을 만듭니다.
3. [Frida Gadget 17.19.0](https://github.com/frida/frida/releases/tag/17.19.0)의 windows-x86.dll.xz를 ../gadget.xz로 준비합니다. Frida의 COPYING과 GNU Library GPL v2를 ../notices/frida-COPYING.txt와 ../notices/frida-COPYING.LIB.txt로 저장합니다.
4. requirements.txt를 설치하고 아래 순서로 실행합니다. 마지막 ZIP은 생성한 뒤 새 순정 복사본에서 시작과 메뉴를 검증하세요. 원본 게임, 테스트 폴더, 개인용 설치 폴더를 배포하지 마세요.

```text
python -m ready.resources "<순정 게임 폴더>" ../upstream ../stage
python -m ready.assemble ..
node ready/check.cjs "<순정 게임 폴더>" ../stage
python ready/package.py .. DRTC-KO-Windows-26930053.zip
```
