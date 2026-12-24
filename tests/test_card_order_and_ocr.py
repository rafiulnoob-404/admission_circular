"""Regression tests for zero-image policy, exact 6-row card order, and Nov 29 fact-check."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / 'index.html').read_text(encoding='utf-8')
UNIS = {u['short']: u for u in json.loads((ROOT / 'data/universities.json').read_text(encoding='utf-8'))['universities']}
CAL = json.loads((ROOT / 'data/calendar.json').read_text(encoding='utf-8'))


class CardOrderAndZeroImages(unittest.TestCase):
    def test_zero_image_files_in_repo(self):
        exts = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}
        found = [
            str(p.relative_to(ROOT))
            for p in ROOT.rglob('*')
            if '.git' not in p.parts and p.is_file() and p.suffix.lower() in exts
        ]
        self.assertEqual(found, [], f'Image files must not exist in repository: {found}')

    def test_no_image_tags_or_jpg_references_in_html_or_json(self):
        for path in list(ROOT.glob('*.html')) + list((ROOT / 'data').glob('*.json')):
            txt = path.read_text(encoding='utf-8')
            self.assertNotIn('<img', txt.lower(), f'Found <img> in {path.name}')
            self.assertNotIn('.jpg', txt.lower(), f'Found .jpg reference in {path.name}')

    def test_all_25_cards_exact_six_row_order(self):
        expected = ['ফরম পূরণ / আবেদন', 'আবেদন ফি', 'ভর্তি পরীক্ষা', 'যোগ্যতা', 'আসন সংখ্যা', 'পরীক্ষার ধরন']
        cards = re.findall(r'<article\b[^>]*data-file="([^"]+)"[^>]*>(.*?)</article>', INDEX, re.S)
        self.assertEqual(len(cards), 25)
        for short, body in cards:
            with self.subTest(card=short):
                rows = re.findall(r'<div class="flash-row"><b>(.*?)</b><p>(.*?)</p></div>', body, re.S)
                self.assertEqual([r[0] for r in rows], expected)
                for label, val in rows:
                    self.assertTrue(val.strip(), f'Empty value for {short} / {label}')

    def test_verified_official_updates(self):
        # DU 3-day official extension to 28 Nov 2026
        self.assertEqual(UNIS['DU']['application_schedule']['end'][:10], '2026-11-28')
        for fn in ('du-admission.html', 'du-science.html', 'du-arts.html', 'du-business.html', 'du-fine-arts.html', 'du-iba.html'):
            self.assertIn('২৮ নভেম্বর', (ROOT / fn).read_text(encoding='utf-8'))
        # AGRI official ACAS-FAQ.pdf verification
        self.assertEqual(UNIS['AGRI']['exam_sort_date'], '2027-01-02')
        agri_page = (ROOT / 'agri-admission.html').read_text(encoding='utf-8')
        for s in ('৩,৭৯৫', '১,৬০০', '২ জানুয়ারি ২০২৭', '১,০৬৬', '৭০৫'):
            self.assertIn(s, agri_page)
        # RU official 3,956 seats & B unit 3-4 PM 2nd shift
        ru_page = (ROOT / 'ru-admission.html').read_text(encoding='utf-8')
        for s in ('৩,৯৫৬', '১,৩২০', '১,১০০', '৩:০০–৪:০০'):
            self.assertIn(s, ru_page)
        ru_b = next(e for e in CAL['events'] if e['u'] == 'রাজশাহী বিশ্ববিদ্যালয়' and e['s'] == '2027-02-12')
        self.assertIn('৩:০০–৪:০০', ru_b['n'])
        # RUET application window & MCQ 80Q / 400M + 200M Arch
        self.assertEqual(UNIS['RUET']['application_schedule']['start'][:10], '2026-12-12')
        self.assertEqual(UNIS['RUET']['application_schedule']['end'][:10], '2027-01-07')
        ruet_page = (ROOT / 'ruet-admission.html').read_text(encoding='utf-8')
        for s in ('১২ ডিসেম্বর ২০২৬', '৭ জানুয়ারি ২০২৭', '৪০০ নম্বর', '২০০ নম্বর'):
            self.assertIn(s, ruet_page)


if __name__ == '__main__':
    unittest.main()
