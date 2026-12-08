"""Ensure technical strings stay unchanged in generated script resources."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import polib

import build_ko


class CatalogTests(unittest.TestCase):
    def test_shipped_catalog_keys_are_unique(self):
        translations = build_ko.RELEASE_ROOT/'translations'
        script_catalogs = sorted(translations.glob('[0-9][0-9][0-9].po'))
        self.assertEqual(len(script_catalogs), 34)
        for group, native in ((script_catalogs, False), ([translations/'character-names.po'], False),
                              ([translations/'native-ko.po'], True)):
            self.assertTrue(list(build_ko.unique_po_entries(group, native=native)))

    def test_both_native_context_and_msgid_can_name_the_same_key(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = Path(folder)/'duplicate.po'
            catalog.write_text('msgid "Key"\nmsgstr "one"\n\nmsgctxt "Key"\nmsgid "Other"\nmsgstr "two"\n',
                               encoding='utf-8')
            with self.assertRaisesRegex(ValueError, "Duplicate PO key 'Key'"):
                list(build_ko.unique_po_entries([catalog], native=True))


def run_build(base,code,entries,source_hashes=None,*,character_names=None,rel='deathforth/test.df'):
    """Build test.df from code and (msgid, msgstr) entries. Return the build record and the generated text."""
    source = base/'source'
    (source/rel).parent.mkdir(parents=True)
    (source/rel).write_bytes(code)
    summary=base/'summary.json'
    summary.write_text(json.dumps({'source_sha256':{rel:source_hashes or hashlib.sha256(code).hexdigest()}}),encoding='utf-8')
    po=polib.POFile()
    for msgid,msgstr in entries:
        po.append(polib.POEntry(msgctxt=rel,msgid=msgid,msgstr=msgstr))
    po_path=base/'test.po';po.save(str(po_path))
    # A synthetic atlas isolates classification from real font coverage.
    atlas=base/'font.png';Image.new('RGBA',(3072,3072),(255,255,255,255)).save(atlas)
    language=base/'lang.json'
    language.write_text(json.dumps({'string_literal':{'en':{}}}),encoding='utf-8')
    character_po = None
    if character_names is not None:
        character_po = base/'character-names.po'
        names = polib.POFile()
        for msgid, msgstr in character_names:
            names.append(polib.POEntry(msgctxt=rel, msgid=msgid, msgstr=msgstr))
        names.save(str(character_po))
    result=build_ko.build(source,None,summary,[po_path],atlas,language,base/'output',
                          character_names_po=character_po)
    return result,(base/'output/assets/dr2c'/rel).read_text(encoding='utf-8')


class BuildClassificationTests(unittest.TestCase):
    def test_comparison_and_conversion_strings_are_not_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            code=b': check-foo "Foo" $= if 1 else 0 then ;\n"Convert" str>\n"Greeting" print\n'
            entries=[('Foo','\ud478'),('Convert','\ubcc0\ud658'),('Greeting','\uc778\uc0ac')]
            result,generated=run_build(Path(folder),code,entries)
            self.assertIn('"Foo" $=',generated)
            self.assertIn('"Convert" str>',generated)
            self.assertIn('"\uc778\uc0ac" print',generated)
            self.assertEqual(result['translated_script_entries'],1)
            self.assertEqual({row['source'] for row in result['ignored_translations']},{'Foo','Convert'})

    def test_perk_confirmation_localizes_only_title_and_purchase_choice(self):
        script = (
            b': shared-confirm! args( name level handler type exit )\n'
            b'\t<- name cyoa-title!\n'
            b'\tperkdef{ defperks <- name <- type $traitperk desc@ } text!\n'
            b'\tchoice( <- level unlockupgrade? .. <- name pbold .. )choice ;\n'
            b': perk-confirm! args( name cost level handler exit )\n'
        )
        edits = build_ko.perk_confirmation_edits(script, '통제 불가 근육'.encode())
        for start, end, translation in sorted(edits, reverse=True):
            script = script[:start] + translation + script[end:]
        generated = script.decode()
        self.assertIn('dup "T*S*T*C" $= if drop "통제 불가 근육" then', generated)
        self.assertIn('<- name drtc-ko-perk-display cyoa-title!', generated)
        self.assertIn('<- name drtc-ko-perk-display pbold', generated)
        self.assertIn('defperks <- name <- type $traitperk desc@', generated)

    def test_news_back_labels_have_an_explicit_close_handler(self):
        choice = b'\tchoice( "Back" )choice\r\n'
        code = b'cyoa-blank: social\r\n' + choice + b';\r\ncyoa-blank: weblinks\r\n' + choice + b';\r\n'
        with tempfile.TemporaryDirectory() as folder:
            _, generated = run_build(Path(folder), code, [('Back', '뒤로')],
                                     rel='deathforth/news/news.df')
        self.assertEqual(generated.count('choice( "뒤로" )choice: clear-cyoa back-esc'), 2)

    def test_protected_weapon_name_translates_only_as_an_event_title(self):
        code = (b'"Chainsaw Hand" cyoa-title!\n'
                b'"Chainsaw Hand" .perk!\n'
                b'"Chainsaw Hand" print\n')
        with tempfile.TemporaryDirectory() as folder:
            result, generated = run_build(
                Path(folder), code, [('Chainsaw Hand', '전기톱 손')],
                rel='deathforth/events/sc/cyoa-screcruit5.df',
            )
        self.assertEqual(generated, code.decode().replace(
            '"Chainsaw Hand" cyoa-title!', '"전기톱 손" cyoa-title!'))
        self.assertEqual(result['replaced_literal_occurrences'], 1)

    def test_protected_display_rule_refuses_a_moved_title(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, 'Protected display site changed'):
                run_build(Path(folder), b'"Chainsaw Hand" print\n',
                          [('Chainsaw Hand', '전기톱 손')],
                          rel='deathforth/events/sc/cyoa-screcruit5.df')

    def test_trader_rename_localizes_the_name_and_its_choice(self):
        code = (b'"Smellberto" deltrarecruit-rename\n'
                b'choice( "Smellberto" )choice: name-one\n'
                b'"Bad " pchar .name@ $cat pchar .name!\n')
        with tempfile.TemporaryDirectory() as folder:
            result, generated = run_build(
                Path(folder), code, [('Smellberto', '스멜베르토'), ('Bad ', '나쁜 ')],
                character_names=[('Smellberto', '스멜베르토')],
                rel='deathforth/events/trade/trader-camp-region-special6.df',
            )
        self.assertEqual(generated, code.decode().replace(
            'Smellberto', '스멜베르토').replace('"Bad "', '"나쁜 "'))
        self.assertEqual(result['replaced_literal_occurrences'], 3)

    def test_character_catalog_translates_only_the_name_setter(self):
        with tempfile.TemporaryDirectory() as folder:
            code = (b'"Demolitionist" <- chara .name!\n'
                    b'"Demolitionist" print\n'
                    b'chara .name@ "Demolitionist" $= if noop then\n'
                    b'"OtherName" recruitee .name!\n')
            result, generated = run_build(
                Path(folder), code, [('OtherName', '다른이름')],
                character_names=[('Demolitionist', '폭파 전문가')],
            )
            self.assertEqual(generated, code.decode().replace(
                '"Demolitionist" <- chara', '"폭파 전문가" <- chara'))
            self.assertEqual(result['translated_script_entries'], 1)
            self.assertEqual([row['source'] for row in result['ignored_translations']], ['OtherName'])

    def test_character_catalog_rejects_protected_names_and_display_literals(self):
        for name, message in [('???', 'Protected character name'),
                              ('Greeting', 'Invalid character name assignment')]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                with self.assertRaisesRegex(ValueError, message):
                    run_build(Path(folder), b'"???" recruitee .name!\n"Greeting" print\n', [],
                              character_names=[(name, '인사')])

    def test_character_name_comparison_accepts_old_and_new_names(self):
        with tempfile.TemporaryDirectory() as folder:
            code = (b'recruitee .name@ "Ninja" $= if noop then;\n'
                    b'opprecruit .ninjaify "Ninja" rename -2 movex\n'
                    b'"Ninja" print\n')
            result, generated = run_build(
                Path(folder), code, [], character_names=[('Ninja', '닌자')],
                rel='deathforth/events/OPPmode.df',
            )
            self.assertEqual(generated, 'recruitee .name@ dup "Ninja" $= swap "닌자" $= or if noop then;\n'
                                        'opprecruit .ninjaify "닌자" rename -2 movex\n'
                                        '"Ninja" print\n')
            self.assertEqual(result['replaced_literal_occurrences'], 2)

    def test_renamed_character_requires_its_event_comparison(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, 'Missing character name comparison'):
                run_build(Path(folder), b'"Ninja" recruitee .name!\n', [],
                          character_names=[('Ninja', '닌자')])

    def test_mixed_sources_do_not_match_either_supported_build(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source = base/'game'
            (source/'deathforth').mkdir(parents=True)
            first = 'deathforth/first.df'
            second = 'deathforth/second.df'
            old = b'old script'
            new = b'new script'
            (source/first).write_bytes(old)
            (source/second).write_bytes(new)
            old_hash = hashlib.sha256(old).hexdigest()
            new_hash = hashlib.sha256(new).hexdigest()
            summary = base/'summary.json'
            summary.write_text(json.dumps({
                'game_build': '26825145',
                'source_sha256': {first: old_hash, second: old_hash},
                'build_overrides': {'26930053': {first: new_hash, second: new_hash}},
            }), encoding='utf-8')

            output = base/'output'
            with self.assertRaisesRegex(ValueError, f'Source SHA-256 mismatch: {second}'):
                build_ko.build(source, None, summary, [], None, None, output)
            self.assertFalse(output.exists())


class SourceVariantTests(unittest.TestCase):
    """The Linux perkdef.df is the second listed hash and lacks some Windows lines."""
    code=b'"Greeting" print\n'
    entries=[('Greeting','\uc778\uc0ac'),('Windows only','\uc708\ub3c4\uc6b0')]

    def test_variant_source_keeps_lines_it_lacks_in_english(self):
        with tempfile.TemporaryDirectory() as folder:
            result,generated=run_build(Path(folder),self.code,self.entries,['0'*64,hashlib.sha256(self.code).hexdigest()])
            self.assertEqual(generated,'"\uc778\uc0ac" print\n')
            self.assertEqual([(r['source'],r['reason']) for r in result['ignored_translations']],
                             [('Windows only','not in this game version')])

    def test_primary_source_refuses_unknown_lines(self):
        with tempfile.TemporaryDirectory() as folder,self.assertRaisesRegex(ValueError,'Unknown or technical source'):
            run_build(Path(folder),self.code,self.entries)


class RandomNameTableTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root/'game'/'data'
        self.source.mkdir(parents=True)
        self.translations = self.root/'translations'
        self.translations.mkdir()
        names = {'fnames.txt': ['Ann', 'Pat', 'Ann'], 'mnames.txt': ['Pat', 'Jo']}
        inventories = {filename: (len(rows), hashlib.sha256('\n'.join(rows).encode()).hexdigest())
                       for filename, rows in names.items()}
        patcher = patch.object(build_ko, 'RANDOM_NAME_TABLES', inventories)
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.source/'fnames.txt').write_bytes(b'Ann\r\nPat\r\nAnn\r\n')
        (self.source/'mnames.txt').write_bytes(b'Pat\nJo\n')
        (self.translations/'fnames.txt').write_text('앤\n팻\n앤\n', encoding='utf-8')
        (self.translations/'mnames.txt').write_text('팻\n조\n', encoding='utf-8')

    def test_localizes_rows_with_original_order_duplicates_and_line_endings(self):
        overlays, skipped = build_ko.random_name_overlays(self.source.parent, self.translations)
        self.assertEqual(skipped, [])
        self.assertEqual(overlays['data/fnames.txt'][0], '앤\r\n팻\r\n앤\r\n'.encode())
        self.assertEqual(overlays['data/mnames.txt'][0], '팻\n조\n'.encode())
        self.assertEqual(overlays['data/fnames.txt'][1], hashlib.sha256(b'Ann\r\nPat\r\nAnn\r\n').hexdigest())

    def test_custom_source_is_left_to_the_game(self):
        (self.source/'mnames.txt').write_bytes(b'Jo\nPat\n')
        overlays, skipped = build_ko.random_name_overlays(self.source.parent, self.translations)
        self.assertEqual(skipped, ['mnames.txt'])
        self.assertEqual(set(overlays), {'data/fnames.txt'})

    def test_duplicate_names_must_have_the_same_spelling(self):
        (self.translations/'mnames.txt').write_text('패트\n조\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Inconsistent Korean spelling'):
            build_ko.random_name_overlays(self.source.parent, self.translations)


class LoaderVerificationTests(unittest.TestCase):
    def test_compatible_language_files_return_the_verified_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            loader = root / 'loader'
            relative = 'mods/dr2c-mod-loader/assets/lang.json'
            path = loader / relative
            path.parent.mkdir(parents=True)
            variants = [b'V204.0 language file', b'V202.0 language file']
            hashes = [hashlib.sha256(value).hexdigest() for value in variants]
            data = root / 'data'
            data.mkdir()
            (data / 'loader_files.json').write_text(json.dumps({'files': {relative: hashes}}), encoding='utf-8')
            with patch.object(build_ko, 'RELEASE_ROOT', root), patch.object(build_ko, 'LOADER_PATHS', {relative}):
                for value, digest in zip(variants, hashes):
                    path.write_bytes(value)
                    self.assertEqual(build_ko.verified_loader(loader), (loader.resolve(), {relative: digest}))
                path.write_bytes(b'modified language file')
                with self.assertRaisesRegex(ValueError, 'Loader SHA-256 mismatch'):
                    build_ko.verified_loader(loader)


if __name__=='__main__':unittest.main()
