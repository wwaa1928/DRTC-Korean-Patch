"""Build a Windows resources-only language pack from an owned English copy."""
import hashlib, json, sys
from pathlib import Path
from PIL import Image
from build_ko import build, merge_hangul, random_name_overlays
from tools.installer_common import ORIGINAL_EXE, file_sha

game, upstream, out = (Path(x).resolve() for x in sys.argv[1:])
if file_sha(game/'prog.exe') != ORIGINAL_EXE or out.exists():
    raise ValueError('Use an original executable and a new staging directory')
mod = out/'mods/DRTC_KO'
assets = out/'mods/dr2c-mod-loader/assets'
assets.mkdir(parents=True)
atlas = assets/'font_ucs2_12x12.png'
merge_hangul(upstream/'assets'/atlas.name, atlas)
image = Image.open(atlas).convert('RGBA')
padded = Image.new('RGBA',(3584,3584))
for y in range(256):
    for x in range(256):
        cell = image.crop((12*x,12*y,12*x+12,12*y+12))
        # Nearest sampling here duplicates the outermost pixel on each side.
        tile = Image.new('RGBA',(14,14))
        for a,b,c,d in [(0,1,0,1),(1,13,0,12),(13,14,11,12)]:
            tile.paste(cell.crop((c,0,d,12)),(a,1))
        tile.paste(tile.crop((0,1,14,2)),(0,0))
        tile.paste(tile.crop((0,12,14,13)),(0,13))
        padded.paste(tile,(x*14,y*14))
padded.save(assets/'font_ucs2_12x12_padded.png')
digest=lambda data:hashlib.sha256(data).hexdigest()
patches={}
def record(rel, src, edits, result):
    patches[rel] = [digest(src), digest(result), len(result),
                    [[a,b,t.decode('utf8')] for a,b,t in edits]]
po=Path('translations')
report=build(game,None,Path('data/expected_source.json'),[po/f'{i:03}.po' for i in range(1,35)],
             atlas,upstream/'assets/lang.json',mod,native_po=po/'native-ko.po',
             character_names_po=po/'character-names.po',edit_sink=record)
for rel in patches:
    (mod/'assets/dr2c'/rel).unlink()
for rel,(data,original,_) in random_name_overlays(game,po/'random-names')[0].items():
    src=(game/rel).read_bytes()
    record(rel,src,[(0,len(src),data)],data)
(assets/'ko.json').write_text(json.dumps([report['game_build'],patches],ensure_ascii=False,separators=(',',':')),encoding='utf8')
print(report['game_build'],len(patches))
