/* Modified SDL 2.32.10 for the DRTC Korean translation. Windows desktop only.
 * Run once, from SDL_Init on the game thread, before loading game resources. */
static void DRTC_InitKorean(void)
{
    static SDL_bool initialized = SDL_FALSE;
    static const char expected[] = "{\"interaction\":{\"type\":\"script\",\"path\":\"main.js\"},\"runtime\":\"qjs\"}";
    WCHAR path[1024], *leaf;
    DWORD len;
    HANDLE file;
    DWORD count = 0;
    char data[sizeof(expected)];
    if (initialized) return;
    initialized = SDL_TRUE;
    len = GetModuleFileNameW(NULL, path, 900);
    if (len == 0 || len >= 900) return;
    leaf = path + len;
    while (leaf > path && leaf[-1] != L'\\') --leaf;
    if (lstrcmpiW(leaf, L"prog.exe")) return;
    lstrcpyW(leaf, L"mods\\dr2c-mod-loader\\drtc-ko.config");
    file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return;
    if (ReadFile(file, data, sizeof(data), &count, NULL) && count == sizeof(expected)-1 &&
        SDL_memcmp(data, expected, count) == 0) {
        lstrcpyW(leaf, L"mods\\dr2c-mod-loader\\main.js");
        if (GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES) {
            lstrcpyW(leaf, L"mods\\dr2c-mod-loader\\drtc-ko.dll");
            if (LoadLibraryW(path)) {
                DWORD started = GetTickCount();
                char token[40], actual[40];
                DWORD size = SDL_snprintf(token, sizeof(token), "DRTC %lu ", (unsigned long)GetCurrentProcessId());
                lstrcpyW(leaf, L"drtc-ko-startup.log");
                while (GetTickCount() - started < 15000) {
                    HANDLE status;
                    Sleep(25);
                    status = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                                         OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
                    if (status != INVALID_HANDLE_VALUE) {
                        BOOL ok = ReadFile(status, actual, size, &count, NULL);
                        CloseHandle(status);
                        if (ok && count == size && SDL_memcmp(token, actual, size) == 0) break;
                    }
                }
            }
        }
    }
    CloseHandle(file);
}
