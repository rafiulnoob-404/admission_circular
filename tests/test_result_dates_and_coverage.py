import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNIS = {u['short']: u for u in json.loads((ROOT / 'data/universities.json').read_text())['universities']}
CAL = json.loads((ROOT / 'data/calendar.json').read_text())
CARDS = dict(re.findall(r'<article\b[^>]*data-file="([^"]+)"[^>]*>(.*?)</article>',
                        (ROOT / 'index.html').read_text(), re.S))


class ResultsAndCoverage(unittest.TestCase):
    def test_pending_institutions_have_cards_without_unverified_dates_or_rules(self):
        self.assertEqual(set(CARDS), set(UNIS))
        pending_names = {entry['u'] for entry in CAL['tbd']}
        for short in ('IUT', 'DCU', 'DUET'):
            with self.subTest(short=short):
                u = UNIS[short]
                self.assertIn(f"{u['name_bn']} ({short})", pending_names)
                self.assertEqual(u['notice_status'], 'pending')
                self.assertIn(f'href="{u["details_page"]}"', CARDS[short])
                self.assertNotIn('result-note', CARDS[short])
                self.assertFalse(u.get('application_schedule'))
                self.assertFalse(u.get('result_date'))
                self.assertEqual(u['elig_rules'], [])

    def test_results_have_sources_and_calendar_uses_only_known_days(self):
        for short in ('AGRI', 'RUET', 'CUET', 'DU', 'JU'):
            with self.subTest(short=short):
                u = UNIS[short]
                page = (ROOT / u['details_page']).read_text()
                self.assertIn(u['result_date'], CARDS[short])
                self.assertIn(u['result_date'], page)
                refs = page.split('id="reference-links"', 1)[1]
                for url in u['references']['result_sources'].values():
                    self.assertIn(f'href="{url}"', refs)

        by_key = {(e['u'], e['s']): e['n'] for e in CAL['events'] if e.get('t') == 'ফলাফল'}
        self.assertIn('প্রকাশিত', by_key['ঢাকা বিশ্ববিদ্যালয়', '2026-12-13'])
        self.assertIn('প্রকাশিত', by_key['ঢাকা বিশ্ববিদ্যালয়', '2026-12-21'])
        self.assertIn('ACAS', by_key['কৃষি গুচ্ছ (৯ বিশ্ববিদ্যালয়)', '2027-01-07'])
        self.assertIn('সম্ভাব্য', by_key[f"{UNIS['CUET']['name_bn']} (CUET)", '2027-02-04'])
        self.assertIn('সম্ভাব্য', by_key[f"{UNIS['RUET']['name_bn']} (RUET)", '2027-02-08'])
        self.assertFalse(any(name == UNIS['JU']['name_bn'] for name, _ in by_key))
