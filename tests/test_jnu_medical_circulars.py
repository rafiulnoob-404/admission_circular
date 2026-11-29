"""OCR-transcribed November 2026 JnU and Medical circular regressions."""
import json
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JNU = (ROOT / 'jnu-admission.html').read_text()
MED = (ROOT / 'medical-admission.html').read_text()
INDEX = (ROOT / 'index.html').read_text()
UNIS = {u['short']: u for u in json.loads((ROOT / 'data/universities.json').read_text())['universities']}
CAL = json.loads((ROOT / 'data/calendar.json').read_text())

class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = {}
        self.label = self.row = self.cell = None
        self.current = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'div' and attrs.get('aria-label'):
            self.label = attrs['aria-label']
        elif tag == 'table':
            self.current = []
        elif tag == 'tr':
            self.row = []
        elif tag in ('th', 'td') and self.row is not None:
            self.cell = ''
    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data
    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.current.append(self.row)
            self.row = None
        elif tag == 'table':
            self.tables[self.label] = self.current[1:]


def number(s):
    return int(s.translate(str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')))

class SuppliedCirculars(unittest.TestCase):
    def test_no_image_links_and_ocr_text_present(self):
        for page in (JNU, MED):
            self.assertNotIn('.jpg', page)
            self.assertNotIn('<img', page.lower())
            self.assertIn('OCR', page)
        self.assertIn('অধ্যাপক ড. শেখ মো: গিয়াস উদ্দিন', JNU)
        self.assertIn('৫৯.১৪.০০০০.০০০.১০৩.৩১.০০০১.২৬.১৪৮৭', MED)

    def test_jnu_eligibility_and_exam(self):
        parser = TableParser(); parser.feed(JNU)
        rules = {row[0]: row[2] for row in parser.tables['জবি যোগ্যতা']}
        self.assertEqual(rules, {'A': '৭.০০ / ৩.০০', 'B': '৬.০০ / ৩.০০', 'C': '৬.৫০ / ৩.০০', 'D': '৬.০০ / ৩.০০', 'E': '৫.৫০ / ২.৭৫'})
        self.assertIn('B ও D ৬/৩', UNIS['JnU']['elig_summary'])
        for fact in ('২০২৩ বা ২০২৪', '২০২৬', 'সর্বোচ্চ দুই বিষয়ে', 'চারটিতে B', 'তিনটিতে C',
                     '১,২১২', '১,৫১৫', 'MCQ ২৭', 'ব্যবহারিক ৪৫', '০.৭৫', '০.২৫', '৫০ নম্বরের ব্যবহারিক',
                     '১০ দিন পূর্বে', '০৩ দিন পূর্বে', 'Migration Stop'):
            self.assertIn(fact, JNU)
        self.assertEqual(UNIS['JnU']['elig_rules'], [])
        self.assertNotIn('বি/ডি ৬ ও ২.৭৫', INDEX)

    def test_jnu_seats_and_group_breakdown(self):
        parser = TableParser(); parser.feed(JNU)
        tables = [('A বিভাগের শর্ত', 888), ('B বিভাগের শর্ত', 825), ('C বিভাগের আসন', 546),
                  ('D বিভাগের শর্ত', 635), ('E বিভাগের আসন', 63)]
        for label, total in tables:
            with self.subTest(label=label):
                rows = parser.tables[label]
                self.assertEqual(sum(number(row[1]) for row in rows), total)
                if label.startswith(('B ', 'C ', 'D ')):
                    for row in rows:
                        if 'উন্মুক্ত' not in row:
                            self.assertEqual(sum(number(x) if x != '—' else 0 for x in row[2:5]), number(row[1]))
        self.assertEqual(sum(total for _, total in tables), 2957)

    def test_medical_dates_and_application_sms(self):
        u = UNIS['MED']
        self.assertEqual((u['application_schedule']['start'], u['application_schedule']['end']),
                         ('2026-11-25T18:30:00+06:00', '2026-12-03T23:59:59+06:00'))
        app = next(x for x in CAL['applications'] if x['u'] == 'মেডিকেল ও ডেন্টাল (MBBS/BDS)')
        self.assertEqual((app['s'], app['e']), ('2026-11-25', '2026-12-03'))
        self.assertIn('৪ ডিসেম্বর', app['end'])
        event = next(x for x in CAL['events'] if x['u'] == app['u'])
        self.assertEqual(event['s'], '2026-12-18')
        for text in ('৩ ডিসেম্বর ২০২৬', '৪ ডিসেম্বর ২০২৬', '১৪ ডিসেম্বর ২০২৬', '১৭ ডিসেম্বর ২০২৬',
                     'MBBSBDS USERID', 'MBBSBDS YES PIN 11,12,13,14', '16222', '01500121121', 'Choice Reorder'):
            self.assertIn(text, MED)
        self.assertNotIn('১৫–১৮ নভেম্বর', MED)
        self.assertEqual(u['elig_rules'], [])

    def test_medical_eligibility_distribution_and_college_tables(self):
        for text in ('২০২৩ বা তৎপরবর্তী', '২০২৫ বা ২০২৬', '৮.৫০', 'জীববিজ্ঞানে ন্যূনতম গ্রেড পয়েন্ট <b>৩.৫০</b>',
                     '৮.০০', 'এককভাবে কোনো পরীক্ষায় GPA <b>৩.০০</b>',
                     '০.২৫', 'পাস নম্বর <b>৪০</b>', 'SSC/সমমান GPA × ৮', 'HSC/সমমান GPA × ১২',
                     '৫,২৭০', '৫৪৫', '৫,৮১৫', '৩.০০ নম্বর', '১০.০০ নম্বর'):
            self.assertIn(text, MED)
        parser = TableParser(); parser.feed(MED)
        dist = parser.tables['মেডিকেল প্রশ্ন বণ্টন']
        self.assertEqual([number(row[1]) for row in dist], [30, 25, 15, 15, 15])
        self.assertEqual(sum(number(row[1]) for row in dist), 100)
        mbbs_rows = parser.tables['৪০টি সরকারি মেডিকেল কলেজের আসন সারণি'][:-1]
        self.assertEqual(len(mbbs_rows), 40)
        self.assertEqual(sum(number(r[4]) for r in mbbs_rows), 5270)
        bds_rows = parser.tables['৯টি সরকারি ডেন্টাল কলেজ ও ইউনিটের আসন সারণি'][:-1]
        self.assertEqual(len(bds_rows), 9)
        self.assertEqual(sum(number(r[4]) for r in bds_rows), 545)
        centers = parser.tables['১৭টি ভর্তি পরীক্ষা কেন্দ্র ও কোড']
        self.assertEqual(len(centers), 17)

if __name__ == '__main__': unittest.main()
