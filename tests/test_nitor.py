"""NITOR BSc in Physiotherapy 2026-27 (circular dated 29 Nov 2026)."""
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / 'index.html').read_text(encoding='utf-8')
ELIG = (ROOT / 'eligibility.html').read_text(encoding='utf-8')
PAGE = (ROOT / 'nitor-admission.html').read_text(encoding='utf-8')
CAL = json.loads((ROOT / 'data/calendar.json').read_text(encoding='utf-8'))
UNI = next(u for u in json.loads((ROOT / 'data/universities.json').read_text(encoding='utf-8'))['universities'] if u['short'] == 'NITOR')
NAME = 'নিটোর (NITOR) — ফিজিওথেরাপি'


class Nitor(unittest.TestCase):
    def test_dates_match_the_circular_everywhere(self):
        self.assertEqual(UNI['application_schedule']['start'][:10], '2026-12-06')
        self.assertEqual(UNI['application_schedule']['end'], '2027-01-17T23:59:59+06:00')
        self.assertEqual(UNI['exam_sort_date'], '2027-03-19')
        self.assertEqual((UNI['admit_schedule']['start'][:10], UNI['admit_schedule']['end'][:10]), ('2027-03-14', '2027-03-18'))
        app = next(a for a in CAL['applications'] if a['u'] == NAME)
        self.assertEqual((app['s'], app['e']), ('2026-12-06', '2027-01-17'))
        self.assertEqual([e['s'] for e in CAL['events'] if e['u'] == NAME], ['2027-03-19'])
        admit = next(a for a in CAL['admit_cards'] if a['u'] == NAME)
        self.assertEqual((admit['s'], admit['e']), ('2027-03-14', '2027-03-18'))

    def test_card_and_detail_page(self):
        card = re.search(r'<article\b[^>]*data-file="NITOR"[^>]*>.*?</article>', INDEX, re.S).group()
        self.assertIn('href="nitor-admission.html"', card)
        self.assertIn('১৭ জানুয়ারি ২০২৭', card)
        for text in ('0200001767274', '০২০০০০১৭৬৭২৭৪', '01615-577322', 'bpt.admission.nitor222@gmail.com',
                     '১৭ জানুয়ারি ২০২৭', '১৯ মার্চ ২০২৭', '০.২৫', 'ইন্টার্ন ভাতা দেওয়া হয় না'):
            self.assertIn(text, PAGE)

    def test_eligibility_rule(self):
        rule = UNI['elig_rules'][0]
        check = re.search(r'function check\(rule,d\)\{.*?\n\}', ELIG, re.S)[0]
        js = ('function bn(x){return String(x)};function fmt(x){return x.toFixed(2)};' + check +
              '\nconst rule=' + json.dumps(rule, ensure_ascii=False) + ''';
const d={ssc:{year:2024,gpa:4.5},hsc:{year:2026,group:'বিজ্ঞান',gpa:3.5},subj:{}};
if(check(rule,d).state!=='pass')process.exit(1);
if(check(rule,d).checks.some(c=>c.label.includes('৪র্থ')))process.exit(2);
d.ssc.gpa=4.4; if(check(rule,d).state!=='fail')process.exit(3);
d.ssc.gpa=5; d.hsc.gpa=3.49; if(check(rule,d).state!=='fail')process.exit(4);
d.hsc.gpa=4; d.hsc.group='মানবিক'; if(check(rule,d).state!=='fail')process.exit(5);
d.hsc.group='বিজ্ঞান'; d.hsc.year=2024; if(check(rule,d).state!=='fail')process.exit(6);
''')
        subprocess.run(['node', '-e', js], check=True, capture_output=True, text=True)


if __name__ == '__main__':
    unittest.main()
