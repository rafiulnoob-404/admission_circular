import html
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / 'index.html').read_text()
DATA = json.loads((ROOT / 'data/universities.json').read_text())
CHECKER = [{'short':u['short'], 'name_bn':u.get('checker_name_bn',u['name_bn']), 'rules':u.get('elig_rules',[])} for u in DATA['universities']]

EXPECTED_ORDER = ['ফরম পূরণ / আবেদন', 'আবেদন ফি', 'ভর্তি পরীক্ষা', 'যোগ্যতা', 'আসন সংখ্যা', 'পরীক্ষার ধরন']

class EligibilityBriefs(unittest.TestCase):
    def test_six_row_order_and_mirrored_eligibility_on_every_card(self):
        self.assertEqual(len(DATA['universities']), 25)
        for uni in DATA['universities']:
            with self.subTest(uni=uni['short']):
                card = re.search(r'<article\b[^>]*data-file="' + uni['short'] + r'"[^>]*>.*?</article>', INDEX, re.S).group()
                self.assertNotIn('class="elig-brief"', card)
                rows = re.findall(r'<div class="flash-row"><b>(.*?)</b><p>(.*?)</p></div>', card, re.S)
                self.assertEqual([r[0] for r in rows], EXPECTED_ORDER)
                self.assertEqual(html.unescape(rows[3][1]), uni['elig_summary'])
                self.assertEqual(html.unescape(rows[4][1]), uni['seats'])
                self.assertEqual(html.unescape(rows[5][1]), uni['exam_type'])
                self.assertLess(len(rows[3][1]), 220)

    def test_medical_current_notice_and_partial_checker(self):
        med = next(u for u in DATA['universities'] if u['short'] == 'MED')
        check = next(u for u in CHECKER if u['short'] == 'MED')
        card = re.search(r'<article\b[^>]*data-file="MED"[^>]*>.*?</article>', INDEX, re.S).group()
        page = (ROOT / 'medical-admission.html').read_text()
        self.assertEqual(med['elig_rules'], [])
        self.assertEqual(check['rules'], [])
        self.assertEqual(med['exam_time'], 'সকাল ১০টা–১১:১৫')
        self.assertIn('পদার্থবিজ্ঞান ১৫', med['subjects'])
        self.assertEqual(card.count('href="medical-admission.html"'), 1)
        self.assertIn('৮.৫০', page)
        self.assertIn('এককভাবে কোনো পরীক্ষায় GPA <b>৩.০০</b>', page)
        self.assertNotIn('পূর্ণাঙ্গ বিজ্ঞপ্তি অপেক্ষমাণ', page)
        self.assertNotIn('পদার্থবিজ্ঞান ২০', card)
        self.assertNotIn('পুনঃপরীক্ষার শিক্ষার্থীরাও আবেদন করতে পারবেন', card)

if __name__ == '__main__':
    unittest.main()
