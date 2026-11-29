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
