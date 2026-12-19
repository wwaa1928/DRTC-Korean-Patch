"""Adapt the verified Windows loader in the staged copy only."""

_WINDOW = """function drtcFocusedGameWindow() {
        const hwnd = getForegroundWindow();
        if (!hwnd || hwnd.isNull()) return NULL;
        const pid = Memory.alloc(4);
        if (!drtcWindowThread(hwnd, pid) || pid.readU32() !== Process.id) return NULL;
        return drtcKeyboardFocus().isNull() ? NULL : hwnd;
    }
    const drtcWindowThread = new NativeFunction(getGlobalExport('GetWindowThreadProcessId'),
        'uint', ['pointer', 'pointer']);
    const drtcKeyboardFocus = new NativeFunction(getGlobalExport('SDL_GetKeyboardFocus'),
        'pointer', []);
    """

_FOCUS = """if (result.toInt32() === 0 || !this.event) return;
                // SDL_WINDOWEVENT_FOCUS_GAINED. Defer native setup until after polling.
                if (this.event.readU32() === 0x200 && this.event.add(12).readU8() === 12)
                    prepareImeUiDeferred();
                if (Date.now() - consoleSeenAt > 250)"""


def adapt_ime(source, *, modern_sdl=False):
    def replace(old, new, count=1):
        nonlocal source
        if source.count(old) != count:
            raise ValueError('Unexpected Windows IME loader layout')
        source = source.replace(old, new)

    replace('const hwnd = getForegroundWindow();', 'const hwnd = drtcFocusedGameWindow();', 2)
    anchor = 'function installImeUiWindowProc()'
    replace(anchor, _WINDOW + anchor)
    if modern_sdl:
        replace('installImeUiWindowProc();', '/* SDL 2.32 handles IME UI */')
    else:
        # Old SDL drops Backspace from virtual keyboards without a scan code.
        # Preserve the original down/up flags and never rewrite a physical scan.
        forward = 'const result = callWindowProcW('
        replace(forward, """if ((message === 0x100 || message === 0x101) &&
                wParam.toUInt32() === 8 && !(lParam.toUInt32() & 0xff0000)) {
                lParam = ptr((lParam.toUInt32() | 0x000e0000) >>> 0);
            }
            """ + forward)
        # Also keep the existing editor activation path for already focused windows.
        replace('setTimeout(prepareImeUiDeferred, 750);', '')
        replace('if (result.toInt32() === 0 || !this.event ||\n'
                '                    Date.now() - consoleSeenAt > 250)', _FOCUS)
    return source
