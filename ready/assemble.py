from pathlib import Path
import hashlib, lzma, json, sys, shutil
from tools.installer_common import ORIGINAL_EXE, source_builds
from tools.startup_guard import STARTUP_SCRIPTS

work=Path(sys.argv[1]).resolve()
out=work/'stage'
loader=out/'mods/dr2c-mod-loader'
xz=(work/'gadget.xz').read_bytes()
if hashlib.sha256(xz).hexdigest()!='3452648eaf3bb2749b513649d364c2589139ad6dbdea8b321ddef3ae9e4545e9':
    raise ValueError('Incorrect Frida 17.19.0 Windows x86 archive')
(loader/'drtc-ko.dll').write_bytes(lzma.decompress(xz))
(loader/'drtc-ko.config').write_bytes(b'{"interaction":{"type":"script","path":"main.js"},"runtime":"qjs"}')
build,patches=json.loads((loader/'assets/ko.json').read_text('utf8'))
for name in patches:
    (out/'mods/DRTC_KO/assets/dr2c'/name).parent.mkdir(parents=True,exist_ok=True)
sources={k:source_builds()[build][k] for k in STARTUP_SCRIPTS}
js=(work/'mod.js').read_text('utf8')
if js.count('export default require_index();')!=1:
    raise ValueError('Unexpected loader entry')
js=js.replace('export default require_index();','')
# Select the verified UVULA profile even after the game resets its build string.
js=js.replace("globalThis.build_stamp = main_build_stamp().readCString();",
              'globalThis.build_stamp = "JUN-20-2024.10.25";')
js=js.replace("const modsScript = loadMods(modsDir);",
              'const modsScript = [{dir: modsDir + "/DRTC_KO", resourceOnly:true, script:""}];')
js=js.replace("installImeUiWindowProc();", "/* SDL 2.32 handles IME UI */")
js+='\nconst ORIGINAL='+json.dumps(ORIGINAL_EXE)+', STARTUP='+json.dumps(sources)+';\n'
for name in ['tools/startup_guard.js','tools/windows_ui.js','ready/start.js']:
    js+='\n'+Path(name).read_text('utf8')
(loader/'main.js').write_text(js,encoding='utf8')
if (work/'b/SDL2.dll').exists():
    shutil.copyfile(work/'b/SDL2.dll',out/'SDL2.dll')
