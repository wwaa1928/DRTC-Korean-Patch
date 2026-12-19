import unittest
from collections import defaultdict

from tools.display_labels import ORDERS, REPORTS, STATUS, display_edits, literal


class DisplayLabelsTest(unittest.TestCase):
    def test_orders_only_change_in_reports(self):
        block = b' '.join(map(literal, REPORTS))
        source = b': combat_report ' + block + b' : report-orders ' + block
        edits = defaultdict(list)
        labels = dict(zip(REPORTS, ('부숴!', '쏴!', '아무거나', '달려!', '싸워!', '방어')))
        display_edits({ORDERS: source}, labels, edits)
        self.assertEqual(len(edits[ORDERS]), 6)
        for start, end, text in sorted(edits[ORDERS], reverse=True):
            source = source[:start] + text + source[end:]
        self.assertEqual(source.split(b' : report-orders '),
                         [b': combat_report ' + b' '.join(map(literal, labels.values())), block])

    def test_status_keeps_identifiers_and_unknown_names(self):
        source = (b': blahblah menu_selected_charid .trait@ $len .trait@ +text .perk@ +text '
                  + b'weaponid$ +text ' * 3)
        labels = {'Paranoid': '편집증', 'Ultrafit': '초건강', 'Mop': '대걸레',
                  'Oblivious': '눈치 없음', 'Athlete': '운동선수', 'Cricket bat': '크리켓 배트'}
        original = {STATUS: source, 'deathforth/perkdef.df':
                    b'"Paranoid" $trait\n"Ultrafit" $perk\n"Oblivious" $trait\n"Athlete" $perk',
                    'deathforth/weapondef.df': b'custom: Mop\r\ncustom: Cricket bat\r\ncustom: Unknown'}
        edits = defaultdict(list)
        display_edits(original, labels, edits)
        self.assertEqual(set(edits), {STATUS})
        for start, end, text in sorted(edits[STATUS], reverse=True):
            self.assertEqual(start, end)
            source = source[:start] + text + source[end:]
        self.assertEqual(source.count(b'ko-status-label +text'), 5)
        self.assertIn(b'.trait@ $len', source)
        self.assertNotIn(b'Unknown', source)
        for key, value in labels.items():
            self.assertIn(literal(key) + b' $= if drop ' + literal(value), source)

    def test_reject_unsafe_literals(self):
        for value in ['bad"word', 'bad\nword', 'bad\0word']:
            with self.assertRaises(ValueError):
                literal(value)
