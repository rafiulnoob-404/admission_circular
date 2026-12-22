import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / 'index.html').read_text()
ELIG = (ROOT / 'eligibility.html').read_text()
CAL = (ROOT / 'calendar.html').read_text() + (ROOT / 'data/calendar.json').read_text()
UNIS = {u['short']: u for u in json.loads((ROOT / 'data/universities.json').read_text())['universities']}
CHECK = {u['short']: u for u in [{'short':u['short'], 'name_bn':u.get('checker_name_bn',u['name_bn']), 'rules':u.get('elig_rules',[])} for u in json.loads((ROOT / 'data/universities.json').read_text())['universities']]}

class NewNotices(unittest.TestCase):
    def test_butex_rules_and_application(self):
        uni = UNIS['BUTEX']
        self.assertEqual(uni['elig_rules'], CHECK['BUTEX']['rules'])
        self.assertEqual(uni['exam_sort_date'], '2027-01-29')
        self.assertEqual(uni['application_schedule']['end'], '2027-01-10T23:59:59+06:00')
        self.assertIn('৬৩০টি', uni['seats'])
        self.assertIn('2027-01-29', CAL)
        check = re.search(r'function check\(rule,d\)\{.*?\n\}', ELIG, re.S)[0]
        js = 'function bn(x){return String(x)};function fmt(x){return x.toFixed(2)};' + check + '\nconst rule=' + json.dumps(uni['elig_rules'][0], ensure_ascii=False) + ''';
const d={ssc:{year:2024,gpa:4},hsc:{year:2026,group:'বিজ্ঞান',gpa:4},subj:{'গণিত':4.5,'পদার্থবিজ্ঞান':4.5,'রসায়ন':4,'ইংরেজি':4}};
if(check(rule,d).state!=='pass')process.exit(1);
d.subj['ইংরেজি']=3.49; if(check(rule,d).state!=='fail')process.exit(2);
d.subj['ইংরেজি']=NaN; if(check(rule,d).state!=='unknown')process.exit(3);
d.subj['ইংরেজি']=3.5;d.subj['গণিত']=3.5; if(check(rule,d).state!=='fail')process.exit(4);
'''
        subprocess.run(['node', '-e', js], check=True, capture_output=True, text=True)

    def test_butex_notice_ocr_text_and_header(self):
        detail = (ROOT / 'butex-admission.html').read_text()
        for text in ('বিজ্ঞপ্তির তারিখ: ১৯ নভেম্বর ২০২৬', 'BUT YES PIN', 'BUT HELP USER',
                     'ইয়ার্ন ইঞ্জিনিয়ারিং', '০১৫০০-১২১১২১', '০১৫৫৪-৯২৬২২০', 'রাশেদা বেগম দিনা'):
            self.assertIn(text, detail)
        self.assertNotIn('.jpg', detail)
        self.assertIn('butex-admission.html', INDEX)
        self.assertIn('buet-admission.html', INDEX)
        for path in ROOT.glob('*.html'):
            page = path.read_text()
            self.assertNotIn('সর্বশেষ আপডেট: <span class="bd">১১ নভেম্বর ২০২৬</span>', page)
            if 'data-bd-today' in page:
                self.assertIn('src="today.js"', page)

    def test_bup_and_ruet_calendar(self):
        self.assertEqual(UNIS['BUP']['application_schedule']['end'][:10], '2027-01-05')
        for day in ['2027-01-16', '2027-01-22', '2027-01-23', '2027-01-28']:
            self.assertIn(day, CAL)
        events = json.loads((ROOT / 'data/calendar.json').read_text())['events']
        self.assertFalse(any(e['s'] == '2027-01-14' and ('BUP' in e['u'] or 'RUET' in e['u']) for e in events))
        self.assertEqual(UNIS['RUET']['exam_sort_date'], '2027-01-28')
        self.assertEqual(UNIS['RUET']['application_schedule']['start'][:10], '2026-12-12')
        self.assertIn('FMS', (ROOT / 'bup-admission.html').read_text())

    def test_verified_schedules_and_remaining_conflicts(self):
        self.assertEqual(UNIS['AGRI']['exam_sort_date'], '2027-01-02')
        self.assertIn('৩,৭৯৫', UNIS['AGRI']['seats'])
        self.assertIn('১,৬০০', UNIS['AGRI']['fee'])
        self.assertEqual(UNIS['MIST']['application_schedule']['start'], '2026-12-21T10:00:00+06:00')
        self.assertEqual(UNIS['MIST']['exam_sort_date'], '2027-02-05')
        self.assertIn('2027-02-05', CAL)
        for name in ['index.html', 'calendar.html', 'eligibility.html']:
            page = (ROOT / name).read_text()
            self.assertIn('data-bd-today', page)
            self.assertNotIn('সাইটের আপডেট:', page)
            self.assertIn('today.js', page)
        self.assertIn("timeZone: 'Asia/Dhaka'", (ROOT / 'today.js').read_text())

if __name__ == '__main__': unittest.main()
