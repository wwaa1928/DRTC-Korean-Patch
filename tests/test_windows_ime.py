import shutil
import subprocess
import unittest

from tools.windows_ime import adapt_ime


class WindowsImeTests(unittest.TestCase):
    def test_reject_layout_change(self):
        with self.assertRaises(ValueError):
            adapt_ime('function installImeUiWindowProc() {}')

    @unittest.skipUnless(shutil.which('node'), 'requires node')
    def test_focus_and_virtual_keyboard(self):
        fixture = """function installImeUiWindowProc() {const hwnd = getForegroundWindow();}
function restore() {const hwnd = getForegroundWindow();return hwnd;}
setTimeout(prepareImeUiDeferred, 750);
function poll(result) {
    if (result.toInt32() === 0 || !this.event ||
                    Date.now() - consoleSeenAt > 250) return;
}
function forward(message,wParam,lParam) {
    const result = callWindowProcW(lParam);
    return result;
}
"""
        mocks = """
const assert = require('node:assert/strict'), NULL = null, Process = {id: 10};
let owner = 11, focused = true, prepares = 0;
const windowRef = {isNull: () => false}, getForegroundWindow = () => windowRef;
const Memory = {alloc: () => ({readU32: () => owner})};
function getGlobalExport(name) {return name;}
function NativeFunction(name) {
    if (name === 'GetWindowThreadProcessId') return () => 1;
    if (name === 'SDL_GetKeyboardFocus') return () => ({isNull: () => !focused});
    throw Error(name);
}
const consoleSeenAt = 0, prepareImeUiDeferred = () => ++prepares;
const ptr = n => ({toUInt32: () => n}), callWindowProcW = p => p.toUInt32();
"""
        checks = """
assert.equal(restore(), null);
owner = 10;
focused = false;
assert.equal(restore(), null);
focused = true;
assert.equal(restore(), windowRef);
for (const code of [13, 12]) {
    const event = {readU32: () => 512, add: () => ({readU8: () => code})};
    poll.call({event}, {toInt32: () => 1});
}
assert.equal(prepares, 1);
assert.equal(forward(256, ptr(8), ptr(1)), 0xe0001);
assert.equal(forward(257, ptr(8), ptr(0xc0000001)), 0xc00e0001);
assert.equal(forward(256, ptr(8), ptr(0x10001)), 0x10001);
assert.equal(forward(256, ptr(9), ptr(1)), 1);
"""
        adapted = adapt_ime(fixture)
        self.assertNotIn('setTimeout(prepareImeUiDeferred', adapted)
        subprocess.run(['node', '-e', mocks + adapted + checks], check=True)
