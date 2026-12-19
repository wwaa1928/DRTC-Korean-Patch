"""Create the standalone ZIP. Never use a game installation as the staging directory."""
import json, sys, zipfile
from pathlib import Path
work=Path(sys.argv[1]).resolve()
stage=work/'stage'
upstream=work/'upstream'
names=['SDL2.dll','mods/DRTC_KO/Galmuri-LICENSE.txt','mods/DRTC_KO/package.json',
       'mods/DRTC_KO/index.js','mods/DRTC_KO/assets/dr2c/i18n/ko.json',
       'mods/DRTC_KO/assets/font_ucs2_12x12.png','mods/DRTC_KO/assets/lang.json']
names+=['mods/dr2c-mod-loader/'+n for n in ('drtc-ko.dll','drtc-ko.config','main.js',
        'assets/font_ucs2_12x12.png','assets/font_ucs2_12x12_padded.png','assets/ko.json')]
if set(names)!={p.relative_to(stage).as_posix() for p in stage.rglob('*') if p.is_file()}:
    raise ValueError('Unexpected or missing files in stage')
for name in names:
    if b'c:/users/' in (stage/name).read_bytes().replace(b'\\',b'/').lower():
        raise ValueError('Local path in '+name)
licenses={'SDL.txt':work/'SDL/LICENSE.txt','sevenshape.txt':upstream/'LICENSE',
          'fusion-pixel.txt':upstream/'assets/font_ucs2_12x12.png.LICENSE'}
for name in ('COPYING','COPYING.LIB'):
    licenses['frida-'+name+'.txt']=work/'notices'/('frida-'+name+'.txt')
modules=set()
for k in json.loads((work/'meta.json').read_text())['inputs']:
    if k.startswith('node_modules/'):
        modules.add('/'.join(k.split('/')[:3 if k.startswith('node_modules/@') else 2]))
for k in sorted(modules):
    if k.endswith('/frida-java-bridge'): continue # same wxWindows license as Gadget
    licenses['npm-'+Path(k).name+'.txt']=next((upstream/k).glob('LICENSE*'))
with zipfile.ZipFile(sys.argv[2],'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    z.write('ready/README-KO.txt','README-KO.txt')
    for p in sorted(stage.rglob('*')):
        z.write(p,p.relative_to(stage).as_posix())
    for name,p in licenses.items():
        z.write(p,'mods/DRTC-KO-notices/'+name)
