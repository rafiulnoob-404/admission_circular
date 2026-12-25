"""
Uniform card + detail-page structure guards for the 2026–27 refactor.

The flash card on `index.html` and every `<name>-admission.html` detail page are
generated from one source (`data/universities.json` via `build_details.py` →
`sync_dates.py`). These tests pin the end-user contract:

* every detail page shows the same six numbered sections in order;
* the per-unit exam table is byte-identical in content on the card and on the
  detail page (same source);
* the spec-required card items exist (বিশেষ শর্ত, GPA, ফলাফল প্রকাশ note when
  a result date is published, বিস্তারিত লিংক, ভর্তি ওয়েব লিংক); যোগ্য তালিকা
  shows only a caveat with real data — never a placeholder;
* no card or detail page defers information to a link — the phrases
  "দেখুন / দেখো / যাচাই করুন" must not appear (info is in-page or honestly
  pending; links live at the end of the page as references).
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNI = json.loads((ROOT / 'data' / 'universities.json').read_text(encoding='utf-8'))['universities']
INDEX = (ROOT / 'index.html').read_text(encoding='utf-8')
PAGES = {u['short']: (ROOT / u['details_page']).read_text(encoding='utf-8') for u in UNI}

SECTION_TITLES = [
    '১. প্রতিষ্ঠানের বেসিক তথ্য',
    '২. ইউনিট · ডিপার্টমেন্ট ও বিষয় তালিকা',
    '৩. ইউনিটভিত্তিক পরীক্ষার মানবণ্টন ও ফি',
    '৪. পরীক্ষার সমস্ত শর্তাবলী',
    '৫. বাকি তথ্য',
    '৬. রেফারেন্স লিংক (শুধু)',
]

DEFERRAL = ['দেখুন', 'দেখো', 'যাচাই করুন']


def card_html(short: str) -> str:
    m = re.search(r'<article\b[^>]*data-file="%s"[^>]*>.*?</article>' % re.escape(short), INDEX, re.S)
    assert m, f'card {short} missing from index.html'
    return m.group(0)


def table_rows(table_html: str) -> list[str]:
    """Normalise body rows: tags stripped, cells space-joined, ` · ` collapsed."""
    tbody = re.search(r'<tbody>(.*?)</tbody>', table_html, re.S)
    if tbody:
        table_html = tbody.group(1)
    rows = []
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', table_html, re.S):
        cells = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', c)).strip() for c in
                 re.findall(r'<t[dh][^>]*>.*?</t[dh]>', row, re.S)]
        text = ' '.join(cells)
        text = text.replace(' · ', ' ')
        text = re.sub(r'\s+', ' ', text).strip()
        if text:
            rows.append(text)
    return rows


class UniformStructure(unittest.TestCase):
    def test_every_detail_page_has_ordered_sections(self):
        for short, html in PAGES.items():
            pos = -1
            for title in SECTION_TITLES:
                i = html.find('<h2>' + title + '</h2>')
                self.assertGreater(i, -1, f'{short}: missing section «{title}»')
                self.assertGreater(i, pos, f'{short}: section «{title}» out of order')
                pos = i

    def test_detail_pages_have_reference_only_footer_and_no_deferrals(self):
        for short, html in PAGES.items():
            for bad in DEFERRAL:
                self.assertNotIn(bad, html, f'{short}-admission.html: deferral phrasing «{bad}»')
            self.assertIn('অফিসিয়াল বিজ্ঞপ্তি ও তথ্য', html)
            self.assertIn('card-history', html)
            self.assertIn('id="reference-links"', html)

    def test_unit_fee_table_matches_between_card_and_detail(self):
        for u in UNI:
            card = card_html(u['short'])
            mb = re.search(r'<div class="unit-block">.*?</table></div>', card, re.S)
            self.assertIsNotNone(mb, f"{u['short']}: card missing .unit-block")
            card_rows = table_rows(mb.group(0))
            page = PAGES[u['short']]
            mt = re.search(r'<table class="unit-fee-table">.*?</table>', page, re.S)
            self.assertIsNotNone(mt, f"{u['short']}: detail missing .unit-fee-table")
            detail_rows = table_rows(mt.group(0))
            self.assertEqual(card_rows, detail_rows,
                             f"{u['short']}: card and detail unit tables differ")
            self.assertTrue(any('ফি' in r or r for r in card_rows))

    def test_cards_expose_all_spec_items(self):
        for u in UNI:
            card = card_html(u['short'])
            self.assertIn('class="dlbtn"', card,
                          f"{u['short']}: missing details link button")
            self.assertIn(u['details_page'], card,
                          f"{u['short']}: card missing detail-page link")
            self.assertIn('class="sitelnk"', card,
                          f"{u['short']}: card missing admission web link")
            has_fee_col = any(r.get('fee') for r in (u.get('unit_list') or []))
            self.assertEqual('unit-table has-fee' in card, has_fee_col,
                             f"{u['short']}: has-fee column mismatch")
            # বিশেষ শর্ত (curated) — non-empty and deferral-free on every card
            self.assertTrue((u.get('special_condition') or '').strip(),
                            f"{u['short']}: missing special_condition")
            for bad in DEFERRAL:
                self.assertNotIn(bad, u['special_condition'])
            self.assertIn('বিশেষ শর্ত', card)
            # GPA line when the circular publishes one
            if (u.get('gpa_requirement') or '').strip():
                self.assertIn('gpa-note', card,
                              f"{u['short']}: gpa_requirement set but GPA note missing on card")
            # যোগ্য তালিকা — caveat when known; placeholder row is banned
            has_caveat = 'class="flash-caveat"' in card
            self.assertEqual(bool(u.get('card_shortlist_text')), has_caveat,
                             f"{u['short']}: shortlist caveat mismatch")
            self.assertNotIn('shortlist-note', card,
                             f"{u['short']}: placeholder যোগ্য তালিকা row must not be rendered")
            self.assertNotIn('এখনো জানানো হয়নি', card,
                             f"{u['short']}: placeholder text banned on cards")
            # ফলাফল প্রকাশ — note only when the circular publishes a result date
            result = (u.get('result_date') or '').strip()
            if result:
                self.assertIn('result-note', card,
                              f"{u['short']}: result_date set but result note missing on card")
                self.assertIn('ফলাফল প্রকাশ', card)
                self.assertIn(result.split(' (')[0], card,
                              f"{u['short']}: result date not shown on card")
            else:
                self.assertNotIn('result-note', card,
                                 f"{u['short']}: unexpected result note on card")
            # ৫. বাকি তথ্য row for known result dates (details page)
            if result:
                self.assertIn('ফলাফল: ' + result, PAGES[u['short']],
                              f"{u['short']}: result date missing from details page")

    def test_detail_pages_mark_shared_table_as_shared(self):
        for short, html in PAGES.items():
            self.assertIn('এই সারণিটি মেইন ফ্ল্যাশ কার্ডেও হুবহু একইভাবে দেখানো হয়েছে।',
                          html, f'{short}: shared-table note missing')

    def test_gpa_notes_do_not_contradict_blank_requirement(self):
        """Universities without a published GPA rule must not show a GPA note."""
        for u in UNI:
            card = card_html(u['short'])
            if not (u.get('gpa_requirement') or '').strip():
                self.assertNotIn('gpa-note', card, f"{u['short']}: unexpected GPA note")


if __name__ == '__main__':
    unittest.main()
