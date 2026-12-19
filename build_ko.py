"""Build a resources-only Korean DRTC mod from verified English source + PO.

Python 3.10+, polib. The game/backup and original PO batches are read-only.
The output folder must be outside the source tree and is never recursively deleted.
"""
from pathlib import Path, PurePosixPath
import argparse, collections, hashlib, json, re, shutil, tempfile, unicodedata
import sys
sys.dont_write_bytecode=True
from tools.source_lexer import lex_literals, classify_literal
from tools.installer_common import allowed_hashes, source_builds

FORMAT = re.compile(r"(?<!\d)%(?:\d+\$)?[-+#0']*(?:\d+|\*)?(?:\.(?:\d+|\*))?(?:hh|h|ll|l|j|z|t|L)?[diuoxXfFeEgGaAcspn%]")
PARTICLE = re.compile(r'^(?:은\(는\)|이\(가\)|을\(를\)|와\(과\)|\(으\)로|의|에게|에서|에|은|는|이|가|을|를|와|과|도|만|로|으로|께|한테)')
PRONOUN_TOKEN = re.compile(r'(?<![A-Za-z])E(?:HIS|HE|HIM|HER|SHE)(?![A-Za-z])')
# Fortune prefixes already supply a separator before this dynamically picked tail.
SPACE_SUPPLIED_BY_PREVIOUS = {' die a terrible death!'}


def protected(s):
    return [ord(c) for c in s if ord(c)<32 or 0xe000<=ord(c)<=0xe0ff]


def whitespace_edges(s):
    # Newlines/tabs are independently checked in their exact sequence.
    return re.match(r'^ *',s)[0], re.search(r' *$',s)[0]


def restore_edges(source, translated):
    if source in SPACE_SUPPLIED_BY_PREVIOUS:
        return translated
    start,end=whitespace_edges(source)
    # An intentional Korean particle joins directly to the preceding name.
    if start and not translated.startswith((' ','\t','\r','\n')) and not PARTICLE.match(translated):
        translated=start+translated
    if end and not translated.endswith((' ','\t','\r','\n')):
        translated+=end
    return translated


def check(source, translated, label, atlas, script=True, empty=False):
    errors=[]
    if unicodedata.normalize('NFC',translated)!=translated:
        errors.append('not NFC')
    if script and '"' in translated:
        errors.append('double quote breaks DeathForth literal')
    if not script and translated.count('"')>source.count('"'):
        errors.append('added double quote')
    if FORMAT.findall(source)!=FORMAT.findall(translated) or source.count('%')!=translated.count('%'):
        errors.append('printf placeholder order/type/count changed')
    if protected(source)!=protected(translated):
        errors.append('control/icon/newline/tab sequence changed')
    if PRONOUN_TOKEN.findall(source)!=PRONOUN_TOKEN.findall(translated):
        errors.append('epilogue pronoun replacement tokens changed')
    if not empty:
        original_start,original_end=whitespace_edges(source)
        translated_start,translated_end=whitespace_edges(translated)
        if original_start and not translated_start and source not in SPACE_SUPPLIED_BY_PREVIOUS and not (PARTICLE.match(translated) or translated.startswith(('\t','\r','\n'))):
            errors.append('leading whitespace changed')
        if original_end and not translated.endswith((' ','\t','\r','\n')):
            errors.append('trailing whitespace changed')
    for c in set(translated):
        cp=ord(c)
        if cp<=0x7f or 0xe000<=cp<=0xe0ff:
            continue
        if cp>0xffff:
            errors.append(f'non-BMP character U+{cp:X}')
        elif not atlas.crop(((cp&255)*12,(cp>>8)*12,(cp&255)*12+12,(cp>>8)*12+12)).getchannel('A').getbbox():
            errors.append(f'empty atlas glyph U+{cp:04X}')
    if errors:
        raise ValueError(f'{label}: '+ '; '.join(errors))


def safe_relative(path):
    p=PurePosixPath(path.replace('\\','/'))
    if p.is_absolute() or '..' in p.parts or ':' in path or not p.parts or p.parts[0]!='deathforth' or p.suffix!='.df':
        raise ValueError(f'Unsafe/non-script PO context: {path}')
    return p.as_posix()


def technical_row(row):
    # Inspect the code after the closing quote, not words inside the literal.
    context=row.get('source_context','')
    tail=context.split('"'+row['source']+'"',1)[-1] if '"'+row['source']+'"' in context else ''
    line=(tail.splitlines()[0] if tail.splitlines() else tail).split('"',1)[0].split('//',1)[0]
    return bool(re.search(r'(?:\$anew|\$load|\$picklocid|only-with-door|evaluate|\.name!|\.trait!|\.perk!)(?:\s|$)',line) or
                re.search(r'\b(?:DBG|ABORT)\b',line) or
                re.search(r'(?:^|\s):(?:map|tags|tiles|script[A-Z]|size|off)\s',row['source']) or
                re.search(r'^(?:DBG\b|ABORT(?:[:!]|$)|Oldstats-transfer:|old-total-)|APPLIED ON CHAR',row['source']) or
                row['source'] in {'TRANSIENT','DBG','ABORT'})


# Match the receiver and setter after a verified quoted literal.
CHARACTER_NAME_ASSIGNMENT = re.compile(
    rb'[ \t]+(?:<-[ \t]+\S+|cchar|rchar|pchar|lt|recruitee|over)[ \t]+\.name!(?=\s|$)'
)


# Each of these names is also used in a verified event comparison.
CHARACTER_NAME_COMPARISONS = {
    'deathforth/events/OPPmode.df': {'Ninja', 'Knight', 'Anime-chan', 'L@nk'},
    'deathforth/events/rareloc/wyk.df': {
        'GOOBS', 'Brawli', 'The Danamal', 'Romcomm', 'Farrington', 'Dagwood', 'Firecrow',
    },
    'deathforth/events/trade/trader-camp-region-special5.df': {'BRYU'},
}
COMPARISON_NAMES = set().union(*CHARACTER_NAME_COMPARISONS.values())
CHARACTER_NAME_RECEIVER = re.compile(rb'(?:^|[ \t])(?:cchar|recruitee)[ \t]+\.name@[ \t]+$')
CHARACTER_NAME_EQUALITY = re.compile(rb'[ \t]+\$=(?=\s|$)')
CHARACTER_NAME_RENAME = re.compile(rb'[ \t]+rename(?=\s|$)')
ADDITIONAL_NAME_ASSIGNMENTS = {
    ('deathforth/charmisc.df', 'R*O*U*S'): rb' +else "Gnort" then <- chara \.name!',
    ('deathforth/charmisc.df', 'Gnort'): rb' +then <- chara \.name!',
    ('deathforth/events/finale/end-of-the-road.df', 'Mountie'): rb' +canuck \.name!',
    ('deathforth/events/rareloc/region/city-bruce.df', 'Bryce Lu'): rb' +rescue \.name!',
    ('deathforth/events/trade/trader-camp-region-special6.df', 'Smellberto'): rb' +deltrarecruit-rename',
    ('deathforth/events/trade/trader-camp-region-special6.df', 'Harry Hamm'): rb' +deltrarecruit-rename',
}

# Sumo is also a perk name. Only the OPP character setter may change it.
PROTECTED_NAME_ASSIGNMENTS = {('deathforth/events/OPPmode.df', 'Sumo')}


# Limit shared identifiers to the reviewed display operation and occurrence count.
REVIEWED_DISPLAY_SITES = {
    ('deathforth/charmisc.df', 'ck'): (rb'[ \t]+\$\)[ \t]+swap[ \t]+\.name!(?=\s|$)', 1),
    ('deathforth/events/common/RETINA.df', 'Defective'): (rb'[ \t]+endof(?=\s|$)', 1),
    ('deathforth/events/unlock/perk2.df', 'T*S*T*C'): (
        rb'[ \t]+(?:"perk-tstc"[ \t]+gstats\{[ \t]+perk-tstc[ \t]+\}[ \t]+perk-buy!|'
        rb"TSTC_COST[ \t]+perk-tstc[ \t]+zpview[ \t]+'[ \t]+perk2-tstc[ \t]+perk-view!)(?=\s|$)", 2),
    ('deathforth/events/unlock/ztown-npc.df', 'M.O.A.R'): (rb'[ \t]+ice(?=\s|$)', 1),
    ('deathforth/events/sc/cyoa-screcruit5.df', 'AMERICA'): (rb'[ \t]+fbold[ \t]+\.\.(?=\s|$)', 1),
    ('deathforth/events/sc/cyoa-screcruit5.df', 'Chainsaw Hand'): (rb'[ \t]+cyoa-title!(?=\s|$)', 1),
    ('deathforth/charstatmods.df', 'CARL!'): (rb'[ \t]+endof(?=\s|$)', 12),
    ('deathforth/events/common/common5.df', 'Spiked Bat'): (rb'[ \t]+bbold[ \t]+\.\.(?=\s|$)', 1),
    ('deathforth/events/common/common5.df', 'Branch Trimmer'): (rb'[ \t]+bbold[ \t]+\.\.(?=\s|$)', 1),
    ('deathforth/events/common/common5.df', 'Pirate Cutlass'): (rb'[ \t]+endof(?=\s|$)', 2),
    ('deathforth/events/common/common5.df', 'Sturdy Cleaver'): (rb'[ \t]+endof(?=\s|$)', 2),
    ('deathforth/events/common/common5.df', 'Bardiche'): (rb'[ \t]+endof(?=\s|$)', 1),
    ('deathforth/events/common/common5.df', 'Halberd'): (rb'[ \t]+endof(?=\s|$)', 1),
    ('deathforth/events/trade/trader-camp-region-special7.df', 'Bonesaw'): (rb'[ \t]+rbold[ \t]+\.\.(?=\s|$)', 1),
    ('deathforth/events/trade/trader-camp-region12.df', 'Mega Maul'): (rb'[ \t]+endof(?=\s|$)', 1),
    ('deathforth/events/trade/trader-camp-region12.df', 'Scythe'): (rb'[ \t]+endof(?=\s|$)', 1),
    ('deathforth/events/trade/trader-camp-region12.df', 'Blowtorch XL'): (rb'[ \t]+endof(?=\s|$)', 1),
    ('deathforth/events/trade/trader-camp-region-special6.df', 'Bad '): (
        rb'[ \t]+pchar[ \t]+\.name@[ \t]+\$cat[ \t]+pchar[ \t]+\.name!(?=\s|$)', 1),
    ('deathforth/events/unlock/ztown-npc.df', 'Sniper Rifle'): (rb'[ \t]+ybold(?=\s|$)', 1),
}


def character_name_assignment(data, after_quote, path, name):
    if CHARACTER_NAME_ASSIGNMENT.match(data, after_quote):
        return True
    if path == 'deathforth/events/OPPmode.df' and CHARACTER_NAME_RENAME.match(data, after_quote):
        return True
    pattern = ADDITIONAL_NAME_ASSIGNMENTS.get((path, name))
    return pattern is not None and re.compile(pattern + rb'(?=\s|$)').match(data, after_quote) is not None


def character_name_edits(data, rows, path, name, translated):
    edits = []
    comparisons = 0
    supports_comparison = name in CHARACTER_NAME_COMPARISONS.get(path, ())
    for row in rows:
        start, end = row['byte_start'], row['byte_end']
        after_quote = end + 1
        if character_name_assignment(data, after_quote, path, name):
            edits.append((start, end, translated))
            continue
        comparison = CHARACTER_NAME_EQUALITY.match(data, after_quote)
        if supports_comparison and comparison:
            line_start = data.rfind(b'\n', 0, start) + 1
            if CHARACTER_NAME_RECEIVER.search(data[line_start:start - 1]):
                # Keep the English spelling accepted for existing saves.
                literal = data[start - 1:after_quote]
                expression = b'dup ' + literal + b' $= swap "' + translated + b'" $= or'
                edits.append((start - 1, comparison.end(), expression))
                comparisons += 1
    if not edits or comparisons != int(supports_comparison):
        raise ValueError(f'Invalid character name assignment or comparison: {path}/{name!r}')
    return edits


PERK_CONFIRM_SCRIPT = 'deathforth/events/unlock/perktrait.df'
PERK_CONFIRM_NAME = ('deathforth/events/unlock/perk2.df', 'T*S*T*C', False)
NEWS_BACK = ('deathforth/news/news.df', 'Back', False)


def perk_confirmation_edits(data, translated):
    """Localize the displayed perk name without changing the description lookup."""
    marker = b': shared-confirm! args( name level handler type exit )'
    title = b'<- name cyoa-title!'
    choice = b'<- level unlockupgrade? .. <- name pbold'
    sites = (marker, title, choice)
    if any(data.count(site) != 1 for site in sites):
        raise ValueError('Unexpected perk confirmation display sites.')
    start, title_start, choice_start = (data.index(site) for site in sites)
    if not start < title_start < choice_start < data.index(b': perk-confirm!', choice_start):
        raise ValueError('Unexpected perk confirmation display order.')

    newline = b'\r\n' if b'\r\n' in data else b'\n'
    definition = (b': drtc-ko-perk-display dup "T*S*T*C" $= if drop "'
                  + translated + b'" then ;' + newline)
    return [
        (start, start, definition),
        (title_start, title_start + len(title), b'<- name drtc-ko-perk-display cyoa-title!'),
        (choice_start, choice_start + len(choice), choice.replace(b'<- name pbold', b'<- name drtc-ko-perk-display pbold')),
    ]


def unique_po_entries(paths, *, native=False):
    import polib

    seen = {}
    for path in paths:
        for entry in polib.pofile(str(path)):
            if entry.obsolete:
                continue
            key = (entry.msgctxt or entry.msgid) if native else (entry.msgctxt, entry.msgid)
            location = f'{path.name}:{entry.linenum}'
            if key in seen:
                raise ValueError(f'Duplicate PO key {key!r}: {seen[key]} and {location}.')
            seen[key] = location
            yield entry


def build(source, inventory, summary, po_paths, atlas_path, language_json, output, native_po=None,
          native_samples=None, do_not_translate=None, *, character_names_po=None, edit_sink=None):
    from PIL import Image
    import polib

    source,output=source.resolve(strict=True),output.resolve()
    release=Path(__file__).resolve().parent
    for protected_root in (source,release):
        if output==protected_root or output.is_relative_to(protected_root) or protected_root.is_relative_to(output):
            raise ValueError('Output must not overlap the game or release folder.')
    builds = source_builds(summary)
    candidates = list(builds)
    original = {}
    digests = {}
    for rel in next(iter(builds.values())):
        safe_relative(rel)
        data = (source/rel).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        candidates = [build for build in candidates if digest in allowed_hashes(builds[build][rel])]
        if not candidates:
            raise ValueError(f'Source SHA-256 mismatch: {rel}; no output written.')
        original[rel] = data
        digests[rel] = digest
    if len(candidates) != 1:
        raise ValueError('Source hashes match multiple supported builds; no output written.')
    game_build = candidates[0]
    hashes = builds[game_build]
    variants = {rel for rel, digest in digests.items() if digest != allowed_hashes(hashes[rel])[0]}
    if inventory is None:
        quoted_words={m.group(1) for b in original.values() for m in re.finditer(rb'(?m)^[ \t]*:[ \t]+("[^"\s]+)(?=\s|$)',b)}
        rows=[]
        for rel,b in original.items():
            literals,issues=lex_literals(b,quoted_words)
            if issues:raise ValueError(f'Literal lexer warnings: {rel}: {issues}')
            for item in literals:
                start,end=item['start'],item['end']
                rows.append({'id':f'{rel}:{start}','path':rel,'source':item['source'],
                    'byte_start':start,'byte_end':end,
                    'category':classify_literal(item,b[end+1:end+100]),
                    'source_context':b[max(0,item['opening']-100):min(len(b),end+100)].decode('utf-8','replace')})
    else:
        rows=[json.loads(line) for line in inventory.read_text('utf-8').splitlines()]
    index=collections.defaultdict(list)
    for row in rows:
        rel=safe_relative(row['path'])
        b=original[rel]
        if b[row['byte_start']:row['byte_end']]!=row['source'].encode('utf-8'):
            raise ValueError(f'Inventory byte range mismatch: {row["id"]}')
        index[(rel,row['source'])].append(row)
    atlas=Image.open(atlas_path).convert('RGBA')
    if atlas.size!=(3072,3072):
        raise ValueError('Incorrect font atlas size.')
    if do_not_translate is None:
        do_not_translate=Path(__file__).parent/'data/protected_strings.json'
    if not do_not_translate.is_file():
        raise ValueError('Required comparison-identifier block list is missing.')
    compared=set(json.loads(do_not_translate.read_text('utf-8-sig')))
    # The English catalog is also needed when building script-only samples.
    native_catalog=native_po or Path(__file__).parent/'translations/native-ko.po'
    if not native_catalog.is_file():
        raise ValueError('Required native string catalog is missing.')
    native_ids={e.msgid for e in polib.pofile(str(native_catalog)) if not e.obsolete}
    blocked=compared|native_ids
    translations={}
    ignored=[]
    empty_entries=0
    adjusted_edges=[]
    localized_names = {}
    catalogs = [(path, False) for path in po_paths]
    if character_names_po is not None:
        catalogs.append((character_names_po, True))
    for p, is_character_name in catalogs:
        for e in polib.pofile(str(p)):
            if e.obsolete or not e.msgstr or 'fuzzy' in e.flags:
                continue
            rel=safe_relative(e.msgctxt or '')
            key=(rel,e.msgid)
            display_site = None if is_character_name else REVIEWED_DISPLAY_SITES.get(key)
            allowed_name = is_character_name and (
                e.msgid in COMPARISON_NAMES or key in PROTECTED_NAME_ASSIGNMENTS
            )
            if e.msgid in blocked and display_site is None and not allowed_name:
                if is_character_name:
                    raise ValueError(f'Protected character name: {rel}/{e.msgid!r}')
                ignored.append({'path':rel,'source':e.msgid,'reason':'comparison/native identifier'})
                continue
            candidates = index.get(key, [])
            if is_character_name:
                if e.msgstr == '<EMPTY>':
                    raise ValueError(f'Empty character name: {rel}/{e.msgid!r}')
                if localized_names.setdefault(e.msgid, e.msgstr) != e.msgstr:
                    raise ValueError(f'Conflicting character names: {e.msgid!r}')
            else:
                eligible = [row for row in candidates if row['category'] == 'text-candidate'
                            and not character_name_assignment(original[rel], row['byte_end'] + 1, rel, e.msgid)
                            and (display_site is not None or not technical_row(row))]
                if display_site is not None:
                    suffix, count = display_site
                    pattern = re.compile(suffix)
                    eligible = [row for row in eligible if pattern.match(original[rel], row['byte_end'] + 1)]
                    if len(eligible) != count:
                        raise ValueError(f'Protected display site changed: {rel}/{e.msgid!r}')
                if candidates and not eligible:
                    ignored.append({'path':rel,'source':e.msgid,'reason':'technical literal'})
                    continue
                if not eligible and rel in variants:
                    # Keep lines this game version lacks in English, e.g. Windows-only perk text in the Linux perkdef.df.
                    ignored.append({'path':rel,'source':e.msgid,'reason':'not in this game version'})
                    continue
                if not eligible:
                    raise ValueError(f'Unknown or technical source: {rel}/{e.msgid!r}')
            is_empty=e.msgstr=='<EMPTY>'
            t='' if is_empty else e.msgstr
            if not is_empty and whitespace_edges(e.msgid)!=whitespace_edges(t):
                # Preserve original fragment separators even if a translator omitted them.
                adjusted=restore_edges(e.msgid,t)
                if adjusted!=t:
                    adjusted_edges.append({'path':rel,'source':e.msgid})
                t=adjusted
            check(e.msgid,t,f'{p.name}/{rel}/{e.occurrences}',atlas,empty=is_empty)
            translation_key = (*key, is_character_name)
            if translation_key in translations and translations[translation_key][0] != t:
                raise ValueError(f'Conflicting translations: {key}')
            translated = t.encode('utf-8')
            if is_character_name:
                if not candidates:
                    raise ValueError(f'Invalid character name assignment: {rel}/{e.msgid!r}')
                edits = character_name_edits(original[rel], candidates, rel, e.msgid, translated)
            else:
                edits = [(row['byte_start'], row['byte_end'], translated) for row in eligible]
            translations[translation_key] = (t, edits)
            empty_entries+=int(is_empty)
    for rel, names in CHARACTER_NAME_COMPARISONS.items():
        for name in names & localized_names.keys():
            if (rel, name, True) not in translations:
                raise ValueError(f'Missing character name comparison: {rel}/{name!r}')
    changed={}
    replacements=collections.defaultdict(list)
    for (rel, _, _), (_, edits) in translations.items():
        replacements[rel].extend(edits)
    if PERK_CONFIRM_NAME in translations:
        label, _ = translations[PERK_CONFIRM_NAME]
        if PERK_CONFIRM_SCRIPT in original:
            replacements[PERK_CONFIRM_SCRIPT].extend(
                perk_confirmation_edits(original[PERK_CONFIRM_SCRIPT], label.encode('utf-8')))
    if NEWS_BACK in translations:
        path = NEWS_BACK[0]
        _, labels = translations[NEWS_BACK]
        # The original default action depends on the literal Back label.
        # Explicitly close the dialog when showing its translated label.
        choices = list(re.finditer(rb'(?m)^[ \t]*choice\( "Back" \)choice(?=[ \t]*\r?$)', original[path]))
        if len(choices) != 2 or len(labels) != 2:
            raise ValueError('Unexpected news Back choice layout.')
        replacements[path].extend((choice.end(), choice.end(), b': clear-cyoa back-esc')
                                  for choice in choices)
    lang=json.loads(language_json.read_text('utf-8-sig'))
    ko=dict(lang['string_literal']['en'])
    applied_native=0
    for key,val in (native_samples or {}).items():
        check(key,val,f'native sample {key!r}',atlas,script=False)
        ko[key]=val
    if native_po:
        for e in unique_po_entries([native_po], native=True):
            if not e.msgstr or 'fuzzy' in e.flags:
                continue
            key=e.msgctxt or e.msgid
            t='' if e.msgstr=='<EMPTY>' else e.msgstr
            check(e.msgid,t,f'native {key!r}',atlas,script=False,empty=e.msgstr=='<EMPTY>')
            ko[key]=t
            applied_native+=1
    if native_po:
        from tools.display_labels import display_edits
        display_edits(original, ko, replacements)
        if 'NONE' in ko:
            ko['equipment slot none'] = ko['NONE']
    for rel,edits in replacements.items():
        b=original[rel]
        last_start=len(b)+1
        for start,end,t in sorted(edits,reverse=True):
            if end>last_start:
                raise ValueError(f'Overlapping replacements: {rel}')
            b=b[:start]+t+b[end:]
            last_start=start
        b.decode('utf-8')
        if b!=original[rel]:
            changed[rel]=b
            if edit_sink is not None:
                edit_sink(rel, original[rel], sorted(edits), b)
    ko['ko.Language.Name']='한국어'
    ko['ko.Language.Contributors.List']='wwaa1928, wwwwwwwoooo'
    lang['string_literal']['ko']=ko
    lang['selected_lang']='ko'
    # Do not overwrite stale generated script assets without detecting them.
    resources=output/'assets/dr2c'
    expected_paths={resources/rel for rel in changed}
    stale=[p for p in (resources/'deathforth').rglob('*.df') if p not in expected_paths]
    if stale:
        raise ValueError(f'Stale generated files present; choose a fresh output folder: {stale}')
    output.mkdir(parents=True,exist_ok=True)
    for rel,b in changed.items():
        p=resources/rel
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(b)
    (output/'assets').mkdir(exist_ok=True)
    (output/'assets/lang.json').write_text(json.dumps(lang,ensure_ascii=False,indent=4),'utf-8')
    # Disable the optional template bridge explicitly; direct .df translations
    # do not use it. This matches the loader's missing-catalog fallback quietly.
    (resources/'i18n').mkdir(parents=True,exist_ok=True)
    (resources/'i18n/ko.json').write_text('null\n','utf-8')
    shutil.copy2(atlas_path,output/'assets/font_ucs2_12x12.png')
    license_file=Path(__file__).parent/'licenses/Galmuri-OFL.txt'
    if license_file.is_file():
        shutil.copy2(license_file,output/'Galmuri-LICENSE.txt')
    version = json.loads((release/'package.json').read_text('utf-8'))['version']
    manifest={'name':'DRTC_KO','version':version,'description':'현재 영어 DeathForth 원문에서 생성한 한국어 리소스',
              'author':'wwaa1928, wwwwwwwoooo','dr2cRuntime':'resources-only','type':'commonjs','main':'index.js'}
    (output/'package.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),'utf-8')
    (output/'index.js').write_text('// Resource-only package; hooks are supplied by the installed mod loader.\n','utf-8')
    record={'game_build':game_build,'source_df_hashes_verified':len(hashes),'translated_script_entries':len(translations),
            'replaced_literal_occurrences':sum(len(v) for v in replacements.values()),'generated_df_files':len(changed),
            'native_po_entries_applied':applied_native,'blank_or_fuzzy_translations':'keep English',
            'empty_sentinel_entries':empty_entries,'compared_string_block_count':len(compared),
            'native_string_block_count':len(native_ids),'ignored_translations':ignored,
            'whitespace_edges_restored':adjusted_edges,
            'files':[{'path':rel,'source_sha256':hashlib.sha256(original[rel]).hexdigest(),'output_sha256':hashlib.sha256(b).hexdigest()} for rel,b in changed.items()]}
    return record


RELEASE_ROOT=Path(__file__).resolve().parent
LOADER_PATHS={
    'dr2c-gadget.config','dr2c-gadget.dll',
    'mods/dr2c-mod-loader/index.html','mods/dr2c-mod-loader/index.js',
    'mods/dr2c-mod-loader/main.js','mods/dr2c-mod-loader/package.json',
    'mods/dr2c-mod-loader/assets/font_ucs2_12x12.png',
    'mods/dr2c-mod-loader/assets/lang.json',
}


def verified_loader(loader_root):
    from tools.installer_common import target,file_sha,validate_hash,is_link
    root=Path(loader_root).resolve(strict=True)
    if not root.is_dir() or is_link(root):
        raise ValueError('Loader root must be a regular directory.')
    definition = json.loads((RELEASE_ROOT/'data/loader_files.json').read_text('utf-8'))['files']
    if set(definition)!=LOADER_PATHS:
        raise ValueError('Unexpected loader file inventory.')
    verified = {}
    for rel, expected in definition.items():
        allowed = allowed_hashes(expected)
        for digest in allowed:
            validate_hash(digest)
        path = target(root, rel)
        actual = file_sha(path) if path.is_file() else None
        if actual not in allowed:
            raise ValueError(
                f'Loader SHA-256 mismatch or missing file: {rel}; '
                'use the unmodified V204.2, V204.0, or V202.0 loader folder.'
            )
        verified[rel] = actual
    return root, verified


def merge_hangul(base_path,output):
    from PIL import Image

    with Image.open(base_path) as image:
        base=image.convert('RGBA')
    with Image.open(RELEASE_ROOT/'fonts/hangul_12x12.png') as image:
        overlay=image.convert('RGBA')
    if base.size!=(3072,3072) or overlay.size!=base.size:
        raise ValueError('Incorrect atlas dimensions.')
    for cp in (*range(0xac00,0xd7a4),*range(0x3131,0x318f)):
        x,y=(cp&255)*12,(cp>>8)*12
        # Paste the whole cell, including transparent pixels (e.g. U+3164).
        base.paste(overlay.crop((x,y,x+12,y+12)),(x,y))
    base.save(output)


# Hash the source rows with normalized line endings so the same name order
# can be used on Windows and Linux without mixing different name inventories.
RANDOM_NAME_TABLES = {
    'fnames.txt': (5411, '8ef41bab377347cd5c7685f4822222a68f5472aa8ed6243017495b2530c63a82'),
    'mnames.txt': (2312, '8334477caa0026725eed1578f4e13641564ddbae0c34c8c6f85a15eb27dd1772'),
}


def random_name_overlays(source, translations):
    overlays, skipped, mapped = {}, [], {}
    for filename, (count, digest) in RANDOM_NAME_TABLES.items():
        path = source/'data'/filename
        try:
            raw = path.read_bytes()
            names = raw.decode('utf-8-sig').splitlines()
        except (FileNotFoundError, UnicodeDecodeError):
            skipped.append(filename)
            continue
        normalized = '\n'.join(names).encode('utf-8')
        if len(names) != count or hashlib.sha256(normalized).hexdigest() != digest:
            skipped.append(filename)
            continue

        korean = (translations/filename).read_text('utf-8').splitlines()
        if len(korean) != count:
            raise ValueError(f'Random-name row count changed: {filename}')
        for original, localized in zip(names, korean):
            if (not re.fullmatch(r'[가-힣0-9 -]+', localized)
                    or not re.search(r'[가-힣]', localized)
                    or localized != localized.strip() or len(localized.encode('utf-8')) > 21):
                raise ValueError(f'Invalid Korean random name in {filename}: {localized!r}')
            if mapped.setdefault(original, localized) != localized:
                raise ValueError(f'Inconsistent Korean spelling of {original!r} in {filename}.')
        newline = '\r\n' if b'\r\n' in raw else '\n'
        data = (newline.join(korean) + newline).encode('utf-8')
        overlays['data/'+filename] = (data, hashlib.sha256(raw).hexdigest(), count)
    return overlays, skipped


def build_local(game_root,loader_root,output):
    source=Path(game_root).resolve(strict=True)
    loader,_=verified_loader(loader_root)
    output=Path(output).resolve()
    for root in (source,loader,RELEASE_ROOT):
        if output==root or output.is_relative_to(root) or root.is_relative_to(output):
            raise ValueError('Output must not overlap the game, loader, or release folder.')
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError('Choose a new or empty output folder.')
    temp_base=Path(tempfile.gettempdir()).resolve()
    if any(temp_base==p or temp_base.is_relative_to(p) for p in (source,loader,RELEASE_ROOT)):
        raise ValueError('Temporary storage must be outside the game, loader, and release folder.')
    name_overlays, skipped_names = random_name_overlays(source, RELEASE_ROOT/'translations/random-names')
    with tempfile.TemporaryDirectory(prefix='drtc-ko-atlas-') as folder:
        atlas=Path(folder)/'font.png'
        merge_hangul(loader/'mods/dr2c-mod-loader/assets/font_ucs2_12x12.png',atlas)
        report = build(source,None,RELEASE_ROOT/'data/expected_source.json',
            [RELEASE_ROOT/'translations'/f'{n:03}.po' for n in range(1,35)],
            atlas,loader/'mods/dr2c-mod-loader/assets/lang.json',output,
            native_po=RELEASE_ROOT/'translations/native-ko.po',
            character_names_po=RELEASE_ROOT/'translations/character-names.po')

    for rel, (data, _, _) in name_overlays.items():
        path = output/'assets/dr2c'/rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    report['random_name_rows_applied'] = sum(row[2] for row in name_overlays.values())
    report['random_name_tables_skipped'] = skipped_names
    report['random_name_source_sha256'] = {rel: row[1] for rel, row in name_overlays.items()}
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-root',type=Path,required=True)
    parser.add_argument('--loader-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True,help='New/empty directory outside the game, loader, and release.')
    args=parser.parse_args()
    try:
        result=build_local(args.game_root,args.loader_root,args.output)
        print(json.dumps({k:v for k,v in result.items() if k not in {'files','ignored_translations','whitespace_edges_restored'}},ensure_ascii=False,indent=2))
    except Exception as error:
        print('ERROR: '+str(error),file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':raise SystemExit(main())

