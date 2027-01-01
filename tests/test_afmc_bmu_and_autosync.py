"""Tests for AFMC/AMC/NMCC, BMU, 1 Dec 2026 portal checks, and automatic date sync."""
import json
import re
import subprocess
import unittest
from pathlib import Path

import sync_dates

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / 'index.html').read_text(encoding='utf-8')
ELIG = (ROOT / 'eligibility.html').read_text(encoding='utf-8')
CAL_HTML = (ROOT / 'calendar.html').read_text(encoding='utf-8')
DATA = json.loads((ROOT / 'data/universities.json').read_text(encoding='utf-8'))
UNIS = {u['short']: u for u in DATA['universities']}
CAL = json.loads((ROOT / 'data/calendar.json').read_text(encoding='utf-8'))


class AfmcBmuAndAutoSyncTests(unittest.TestCase):
    def test_afmc_amc_nmcc_notice_across_all_surfaces(self):
        afmc = UNIS['AFMC']
        self.assertEqual(afmc['application_schedule']['start'], '2026-11-29T12:00:00+06:00')
        self.assertEqual(afmc['application_schedule']['end'], '2027-01-04T23:59:59+06:00')
        self.assertEqual(afmc['exam_sort_date'], '2027-01-15')
        self.assertEqual(afmc['elig_rules'], [])
        self.assertEqual(afmc['notice_status'], 'published')

        card = re.search(r'<article\b[^>]*data-file="AFMC"[^>]*>.*?</article>', INDEX, re.S).group()
        self.assertIn('afmc-admission.html', card)
        self.assertIn('১৫ জানুয়ারি ২০২৭', card)
        self.assertIn('৪ জানুয়ারি ২০২৭', card)

        page = (ROOT / 'afmc-admission.html').read_text(encoding='utf-8')
        for phrase in (
            '২৯তম ব্যাচ',
            '১৩তম ব্যাচ',
            'নেভি মেডিকেল কলেজ, চট্টগ্রাম (২য় ব্যাচ)',
            'AFMC YES PIN',
            '২৪ ঘণ্টার মধ্যে',
            '১,০০০',
            '৮.৫০',
            '৩.৫০',
            '১৫ জানুয়ারি ২০২৭',
            'https://afmc.edu.bd/notice-details/84',
        ):
            self.assertIn(phrase, page)

        apps = {a['u']: a for a in CAL['applications']}
        self.assertEqual(
            (apps['আর্মড ফোর্সেস, আর্মি ও নেভি মেডিকেল কলেজ (AFMC/AMC)']['s'],
             apps['আর্মড ফোর্সেস, আর্মি ও নেভি মেডিকেল কলেজ (AFMC/AMC)']['e']),
            ('2026-11-29', '2027-01-04'),
        )
        self.assertTrue(
            any(e['s'] == '2027-01-15' and 'AFMC/AMC' in e['u'] for e in CAL['events'])
        )
        self.assertFalse(any('AFMC' in x['u'] for x in CAL['tbd']))

    def test_bmu_notice_and_real_checker_rules(self):
        bmu = UNIS['BMU']
        self.assertEqual(bmu['application_schedule']['start'], '2026-12-05T00:00:00+06:00')
        self.assertEqual(bmu['application_schedule']['end'], '2026-12-31T23:59:59+06:00')
        self.assertEqual(bmu['exam_sort_date'], '2027-01-29')
        self.assertEqual(len(bmu['elig_rules']), 2)
        self.assertTrue(all(r['partial'] for r in bmu['elig_rules']))

        page = (ROOT / 'bmu-admission.html').read_text(encoding='utf-8')
        for phrase in (
            'FEOS',
            'FET',
            'FMGP',
            'FSA',
            '৯০০',
            '২৯ জানুয়ারি ২০২৭',
            '৩০ জানুয়ারি ২০২৭',
            'B.Sc. (Hons) in Oceanography',
            'BBA in Port Management and Logistics',
            'https://bmu.edu.bd/admission/admission-notice',
        ):
            self.assertIn(phrase, page)

        apps = {a['u']: a for a in CAL['applications']}
        self.assertEqual(
            (apps['বাংলাদেশ মেরিটাইম ইউনিভার্সিটি (BMU)']['s'],
             apps['বাংলাদেশ মেরিটাইম ইউনিভার্সিটি (BMU)']['e']),
            ('2026-12-05', '2026-12-31'),
        )
        for day in ('2027-01-29', '2027-01-30'):
            self.assertTrue(any(e['s'] == day and 'BMU' in e['u'] for e in CAL['events']))

        check_fn = re.search(r'function check\(rule,d\)\{.*?\n\}', ELIG, re.S).group()
        js = (
            'function bn(x){return String(x)};function fmt(x){return x.toFixed(2)};\n'
            + check_fn
            + '\nconst rules=' + json.dumps(bmu['elig_rules'], ensure_ascii=False) + ';\n'
            + r'''
const sciRule = rules[0], allRule = rules[1];
const sciOk = {ssc:{year:2024,gpa:4.0},hsc:{year:2026,group:'বিজ্ঞান',gpa:3.5},subj:{}};
const sciLow = {ssc:{year:2024,gpa:3.5},hsc:{year:2026,group:'বিজ্ঞান',gpa:3.5},subj:{}};
const humOk = {ssc:{year:2023,gpa:3.5},hsc:{year:2025,group:'মানবিক',gpa:3.5},subj:{}};
const oldSsc = {ssc:{year:2022,gpa:4.5},hsc:{year:2026,group:'বিজ্ঞান',gpa:4.5},subj:{}};
if (check(sciRule, sciOk).state !== 'pass') throw Error('sciOk');
if (check(sciRule, sciLow).state !== 'fail') throw Error('sciLow combined < 7.5');
if (check(sciRule, humOk).state !== 'fail') throw Error('hum on sciRule');
if (check(allRule, humOk).state !== 'pass') throw Error('hum on allRule');
if (check(allRule, oldSsc).state !== 'fail') throw Error('oldSsc');
'''
        )
        subprocess.run(['node', '-e', js], check=True, capture_output=True, text=True)

    def test_pending_and_partial_notice_portal_checks(self):
        # SUST, HSTU, CoU and JUST moved to published with their 2026–27 notices (22 Dec 2026 check).
        expected_pending = {'NU', 'AAUB', 'IUT', 'DCU', 'DUET'}
        expected_partial = {'CUET'}
        actual_pending = {u['short'] for u in DATA['universities'] if u.get('notice_status') == 'pending'}
        actual_partial = {u['short'] for u in DATA['universities'] if u.get('notice_status') == 'partial'}
        self.assertEqual(actual_pending, expected_pending)
        self.assertEqual(actual_partial, expected_partial)

        for short in expected_pending:
            with self.subTest(short=short):
                u = UNIS[short]
                self.assertTrue(u.get('portal_status_bn'))
                detail = (ROOT / u['details_page']).read_text(encoding='utf-8')
                self.assertIn(u['portal_checked_at'] + ' পোর্টাল যাচাই', detail)

        cou = UNIS['CoU']
        self.assertEqual(cou['portal_checked_at'], '২২ ডিসেম্বর ২০২৬')
        self.assertTrue(cou.get('portal_status_bn'))
        cou_detail = (ROOT / cou['details_page']).read_text(encoding='utf-8')
        self.assertIn('১৩ ডিসেম্বর ২০২৬', cou_detail)

        # Spot-check the newly published ones that used to be pending/partial.
        for short in ('GST', 'KhU', 'CU', 'RUET'):
            with self.subTest(published=short):
                u = UNIS[short]
                self.assertEqual(u['notice_status'], 'published')
                self.assertEqual(u['portal_checked_at'], '২২ ডিসেম্বর ২০২৬')
                self.assertTrue(u.get('portal_status_bn'))

        tbd_names = {x['u'] for x in CAL['tbd']}
        self.assertIn('জাতীয় বিশ্ববিদ্যালয় (সম্মান)', tbd_names)
        self.assertIn('ইসলামিক ইউনিভার্সিটি অব টেকনোলজি (IUT)', tbd_names)

    def test_sync_dates_cli_check_and_drift_detection(self):
        self.assertEqual(sync_dates.main(['--check']), 0)

        drifted_index = INDEX.replace('১৫ জানুয়ারি ২০২৭ (শুক্রবার)', '২০ জানুয়ারি ২০২৭ (শুক্রবার)', 1)
        repaired_index, idx_drifts = sync_dates.sync_index_html(DATA, drifted_index)
        self.assertTrue(any('AFMC' in d for d in idx_drifts))
        self.assertEqual(repaired_index, INDEX)

        drifted_cal = json.loads(json.dumps(CAL))
        bmu_app = next(a for a in drifted_cal['applications'] if 'মেরিটাইম' in a['u'])
        bmu_app['e'] = '2026-12-20'
        repaired_cal, cal_drifts = sync_dates.sync_calendar_data(DATA, drifted_cal)
        self.assertTrue(any('BMU' in d for d in cal_drifts))
        repaired_bmu = next(a for a in repaired_cal['applications'] if 'মেরিটাইম' in a['u'])
        self.assertEqual(repaired_bmu['e'], '2026-12-31')

    def test_date_sync_js_dhaka_time_and_live_filters(self):
        for page in (INDEX, CAL_HTML, ELIG):
            self.assertIn('src="date-sync.js"', page)

        script = r'''
const fs = require('fs');
const sync = require('./date-sync.js');
const data = JSON.parse(fs.readFileSync('data/universities.json', 'utf8'));
const byShort = Object.fromEntries(data.universities.map(u => [u.short, u]));

// 2026-11-30T20:30:00Z is 2026-12-01 02:30 AM in Dhaka (UTC+6)
const bd = sync.bdTodayParts(Date.parse('2026-11-30T20:30:00Z'));
if (bd.isoDate !== '2026-12-01' || bd.hour !== 2 || bd.minute !== 30) {
  throw Error('Dhaka timezone mismatch: ' + JSON.stringify(bd));
}

// Check exact statuses at 2026-12-01 12:00 PM BST
const dec1Noon = Date.parse('2026-12-01T12:00:00+06:00');
const med = sync.computeApplicationInfo(byShort.MED, dec1Noon);
const afmc = sync.computeApplicationInfo(byShort.AFMC, dec1Noon);
const buet = sync.computeApplicationInfo(byShort.BUET, dec1Noon);
const bmu = sync.computeApplicationInfo(byShort.BMU, dec1Noon);
const mist = sync.computeApplicationInfo(byShort.MIST, dec1Noon);
const gst = sync.computeApplicationInfo(byShort.GST, dec1Noon);
const du = sync.computeApplicationInfo(byShort.DU, dec1Noon);
const ru = sync.computeApplicationInfo(byShort.RU, dec1Noon);

if (med.bucket !== 'open' || med.daysRemaining !== 2) throw Error('MED ' + JSON.stringify(med));
if (afmc.bucket !== 'open' || afmc.daysRemaining !== 34) throw Error('AFMC ' + JSON.stringify(afmc));
if (buet.bucket !== 'open') throw Error('BUET ' + JSON.stringify(buet));
if (bmu.bucket !== 'upcoming' || bmu.daysRemaining !== 4) throw Error('BMU ' + JSON.stringify(bmu));
if (mist.bucket !== 'upcoming') throw Error('MIST ' + JSON.stringify(mist));
if (gst.bucket !== 'upcoming' || gst.daysRemaining !== 14) throw Error('GST ' + JSON.stringify(gst));
if (du.bucket !== 'closed' || ru.bucket !== 'closed') throw Error('DU/RU closed');

const afmcExam = sync.computeExamInfo(byShort.AFMC, dec1Noon);
if (afmcExam.state !== 'upcoming' || afmcExam.daysUntil !== 45) throw Error('AFMC exam ' + JSON.stringify(afmcExam));
const nuExam = sync.computeExamInfo(byShort.NU, dec1Noon);
if (nuExam.state !== 'tbd') throw Error('NU exam ' + JSON.stringify(nuExam));

const duAdmit = sync.computeAdmitInfo(byShort.DU, dec1Noon);
if (duAdmit.state !== 'soon' || duAdmit.daysUntil !== 1) throw Error('DU admit ' + JSON.stringify(duAdmit));
const duAdmitOpen = sync.computeAdmitInfo(byShort.DU, Date.parse('2026-12-03T10:00:00+06:00'));
if (duAdmitOpen.state !== 'open') throw Error('DU admit open ' + JSON.stringify(duAdmitOpen));
const medAdmit = sync.computeAdmitInfo(byShort.MED, dec1Noon);
if (medAdmit.state !== 'soon' || medAdmit.daysUntil !== 13) throw Error('MED admit ' + JSON.stringify(medAdmit));

// JnU's A unit closes before the overall span, so the chip must use its window first
const jnuA = sync.computeAdmitInfo(byShort.JnU, Date.parse('2026-12-22T12:00:00+06:00'));
if (jnuA.state !== 'open' || jnuA.daysUntil !== 3 || jnuA.label.indexOf('A ইউনিট') !== 0) throw Error('JnU A admit ' + JSON.stringify(jnuA));
const jnuLater = sync.computeAdmitInfo(byShort.JnU, Date.parse('2026-12-27T12:00:00+06:00'));
if (jnuLater.state !== 'open' || jnuLater.label.indexOf('A ইউনিট') >= 0) throw Error('JnU later admit ' + JSON.stringify(jnuLater));
'''
        subprocess.run(['node', '-e', script], cwd=ROOT, check=True, capture_output=True, text=True)

    def test_admit_card_calendar_and_sync(self):
        self.assertIn('id="admitCards"', CAL_HTML)
        admit_rows = CAL.get('admit_cards', [])
        self.assertGreaterEqual(len(admit_rows), 14)

        by_short = {}
        for row in admit_rows:
            by_short.setdefault(row['short'], []).append(row)

        for short in ('DU', 'MED', 'KUET', 'JnU', 'JU', 'AGRI', 'BUP', 'AFMC', 'BUET', 'BUTEX', 'BMU', 'MIST', 'RU'):
            self.assertIn(short, by_short, f'Missing {short} in calendar.json admit_cards')

        self.assertEqual((by_short['MED'][0]['s'], by_short['MED'][0]['e']), ('2026-12-14', '2026-12-17'))
        self.assertEqual((by_short['AFMC'][0]['s'], by_short['AFMC'][0]['e']), ('2027-01-12', '2027-01-15'))
        self.assertEqual((by_short['BMU'][0]['s'], by_short['BMU'][0]['e']), ('2027-01-17', '2027-01-28'))
        self.assertEqual((by_short['BUTEX'][0]['s'], by_short['BUTEX'][0]['e']), ('2027-01-17', '2027-01-24'))

        # Verify actual calendar.html JS renders and filters #admitCards properly
        cal_js = re.search(r'<script>\s*(var APPLICATIONS = .*?)</script>', CAL_HTML, re.S).group(1)
        stub = r'''
const nodes={}; function node(id){return nodes[id] ||= {value:'',checked:false,innerHTML:'',children:[],appendChild(x){this.children.push(x)},addEventListener(){}}}
global.document={getElementById:node,createElement(){return {}}};
global.fetch=()=>Promise.resolve({ok:true,json:()=>Promise.resolve(JSON.parse(require('fs').readFileSync('data/calendar.json','utf8')))});
'''
        assertions = r'''
if(!node('admitCards').innerHTML.includes('প্রবেশপত্র (Admit Card) ডাউনলোডের সময়সূচি')) throw Error('admit heading missing');
if(!node('admitCards').innerHTML.includes('১৪ ডিসেম্বর ২০২৬')) throw Error('MED admit missing');
if(!node('admitCards').innerHTML.includes('১২ জানুয়ারি ২০২৭')) throw Error('AFMC admit missing');
node('q').value='মেরিটাইম'; render();
if(!node('admitCards').innerHTML.includes('১৭ জানুয়ারি ২০২৭') || node('admitCards').innerHTML.includes('মেডিকেল ও ডেন্টাল')) throw Error('admit search failed');
node('q').value=''; node('uni').value='ঢাকা বিশ্ববিদ্যালয়'; render();
if(!node('admitCards').innerHTML.includes('আইবিএ') || node('admitCards').innerHTML.includes('কুয়েট')) throw Error('admit uni filter failed');
today=new Date(2028,0,1); node('uni').value=''; node('hp').checked=true; render();
if(node('admitCards').innerHTML !== '') throw Error('hide past admit cards failed');
'''
        subprocess.run(['node', '-e', stub + cal_js + 'setImmediate(()=>{' + assertions + '});'], cwd=ROOT, check=True, capture_output=True, text=True)


if __name__ == '__main__':
    unittest.main()
