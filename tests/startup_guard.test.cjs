const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const test = require('node:test');
const { runInNewContext } = require('node:vm');

const source = readFileSync(join(__dirname, '../tools/startup_guard.js'), 'utf8');
const root = 'C:\\Steam\\DeathRoadToCanada\\';
const executable = root + 'prog.exe';
const script = 'deathforth/weaponfilt.df';
const hash = contents => createHash('sha256').update(contents).digest('hex');

function runGuard(knownFiles, steamBuild = null) {
    const messages = [];
    const run = runInNewContext(source + '\ndrtcKoAllowOverlay;', {
        Process: { mainModule: { path: executable } },
        Checksum: { compute: (algorithm, data) => createHash(algorithm).update(data).digest('hex') },
        File: {
            readAllText() {
                if (steamBuild === null) throw new Error('No Steam metadata');
                return `"AppState"\n{\n\t"buildid"\t\t"${steamBuild}"\n}`;
            },
            readAllBytes(path) {
                if (!knownFiles.has(path)) throw new Error('Missing source');
                return knownFiles.get(path);
            },
            writeAllText(path, message) {
                assert.equal(path, root + 'drtc-ko-startup.log');
                messages.push(message);
            },
        },
    });
    const enabled = run('26825145', hash('patched game'), { [script]: hash('expected script') });
    return { enabled, messages };
}

test('valid installed files allow the Korean loader to start', () => {
    const result = runGuard(new Map([[executable, 'patched game'], [root + script, 'expected script']]));
    assert.equal(result.enabled, true);
    assert.match(result.messages[0], /26825145 검증 완료/);
});

test('a changed Steam script leaves the overlay disabled even with the same executable', () => {
    const result = runGuard(new Map([[executable, 'patched game'], [root + script, 'new script']]));
    assert.equal(result.enabled, false);
    assert.match(result.messages[0], /해시 불일치 \(deathforth\/weaponfilt\.df\)/);
});

test('a different Steam build leaves the overlay disabled even if all checked files match', () => {
    const result = runGuard(new Map([[executable, 'patched game'], [root + script, 'expected script']]),
                            '26830000');
    assert.equal(result.enabled, false);
    assert.match(result.messages[0], /Steam 빌드 26830000 감지/);
});

test('a missing original also leaves the overlay disabled', () => {
    const result = runGuard(new Map([[executable, 'patched game']]));
    assert.equal(result.enabled, false);
    assert.match(result.messages[0], /파일 읽기 실패/);
});

test('Windows late labels are translated only at their verified callers in Korean', () => {
    const windowsUi = readFileSync(join(__dirname, '../tools/windows_ui.js'), 'utf8');
    const hooks = new Map();
    const runtime = {
        language: 'ko',
        Process: { platform: 'windows', arch: 'ia32',
            mainModule: { path: executable, base: { add: rva => rva } } },
        File: {
            readAllText(path) {
                assert.equal(path, root + 'mods/DRTC_KO/assets/lang.json');
                return JSON.stringify({ string_literal: { ko: {
                    'LOADING': '로딩 중', 'Press START to JOIN!': 'START를 눌러 참가!',
                    'Controller connected': '컨트롤러 연결됨',
                    'NONE': '없음', 'JOY %d': '패드 %d', 'JOY OFF': '패드 끔', 'NO JOY': '패드 없음',
                } } });
            },
        },
        Memory: {
            alloc: () => ({ writeByteArray() {}, add: () => ({ writeUtf8String() {} }) }),
            allocUtf8String: text => ({ readCString: () => text }),
        },
        Interceptor: { attach: (address, callbacks) => hooks.set(address, callbacks) },
    };
    runInNewContext(windowsUi + '\ndrtcKoWindowsUi();', runtime);
    const display = (address, returnAddress, index, text) => {
        const args = [];
        args[index] = { readCString: () => text };
        hooks.get(address).onEnter.call({ returnAddress: { equals: rva => returnAddress === rva } }, args);
        return args[index].readCString();
    };
    assert.equal(display(0x38b0, 0x7c77a, 1, 'LOADING'), '로딩 중');
    assert.equal(display(0x38b0, 0x7c77b, 1, 'LOADING'), 'LOADING');
    assert.equal(display(0x4f810, 0x5d622, 0, 'Press START to JOIN!'), 'START를 눌러 참가!');
    const slot = hooks.get(0x7acf0);
    const original = { isNull: () => false, readU8: () => 78, readCString: () => 'NONE' };
    let current = original;
    const field = { readPointer: () => current, writePointer: value => { current = value; } };
    const button = { isNull: () => false, add: offset => { assert.equal(offset, 200); return field; } };
    const context = {};
    slot.onEnter.call(context, [button]);
    assert.equal(current.readCString(), '없음');
    slot.onLeave.call(context);
    assert.equal(current, original);
    runtime.language = 'en';
    assert.equal(display(0x38b0, 0x7c77a, 1, 'LOADING'), 'LOADING');
});
