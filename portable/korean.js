// Single-language entry for DRTC UVULA. No mod discovery or third-party scripts.
const mod = {};
const IOS_STRICT_CODE_SIGNING = false;
const Java = null;
const files = new Set();
const normalize = path => path.replace(/\\/g, '/').replace(/\/+/g, '/').toLowerCase();
const fs = {
    statSync(path) {
        if (!files.has(normalize(path))) throw Error('Use original game resource');
        return { isFile: () => true };
    }
};

function getUnicodeFontAssetPath() {
    return mod.dir + '/assets/font_ucs2_12x12_padded.png';
}

rpc.exports.start = function (folder, resources) {
    if (Process.platform !== 'windows' || Process.arch !== 'ia32' ||
        Process.mainModule.name.toLowerCase() !== 'prog.exe' ||
        !/^DRTC-KO\/run-[a-z0-9_]+$/.test(folder) ||
        Checksum.compute('sha256', File.readAllBytes(Process.mainModule.path)) !==
        'aba4ff1b8ea669b8831d4085c8703c46bdb98e80ddaf35f02bad111637cea105')
        throw Error('Unsupported Death Road to Canada executable');

    mod.dir = folder;
    for (const name of resources) files.add(normalize(folder + '/assets/dr2c/' + name));
    globalThis.mainModule = Process.mainModule;
    globalThis.language = 'ko';
    globalThis.i18n = null;
    LANG = JSON.parse(File.readAllText(folder + '/assets/lang.json')).string_literal.ko;
    LANG_STR = Object.fromEntries(Object.entries(LANG).map(([k,v]) => [k, allocMixedString(v)]));
    initializeWindowsSymbols();
    hookI18n();
    hookWindowsConsoleUtf8Input();
    hookWindowsCustomNameUtf8Input();
    hookWindowsMouseCursorWake();
    hookWindowsTeamLootNameDisplay();
    hookWindowsLateMenuTranslations();
    tryHookWindowsDefinitionCapacity();
    hookUtf8();
    drtcKoWindowsUi();
    return 'ko';
};
