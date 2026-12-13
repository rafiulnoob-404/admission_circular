"""Admission windows must match the cards, and calendar controls work."""
import json
import re
import subprocess
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
CAL = (ROOT / 'calendar.html').read_text() + (ROOT / 'data/calendar.json').read_text()
INDEX = (ROOT / 'index.html').read_text()
DATA = json.loads((ROOT / 'data/universities.json').read_text())
UNIS = {u['short']: u for u in DATA['universities']}
APPS = json.loads((ROOT / 'data/calendar.json').read_text())['applications']

class ApplicationCalendar(unittest.TestCase):
    def test_windows_and_uncertain_dates(self):
        entries = {a['u']:a for a in APPS}
        for u,start,end in [
            ('ঢাকা বিশ্ববিদ্যালয়','2026-11-11','2026-11-28'),
            ('কুয়েট (KUET)','2026-11-10','2026-12-10'),
            ('রাজশাহী বিশ্ববিদ্যালয়','2026-11-15','2026-11-30'),
            ('জগন্নাথ বিশ্ববিদ্যালয়','2026-11-25','2026-12-10'),
            ('চট্টগ্রাম বিশ্ববিদ্যালয়','2026-12-10','2027-01-10'),
            ('কুমিল্লা বিশ্ববিদ্যালয়','2026-12-15','2026-12-31'),
            ('মিস্ট (MIST)','2027-01-05','2027-01-21'),
            ('রাজশাহী প্রকৌশল ও প্রযুক্তি বিশ্ববিদ্যালয় (RUET)','2026-12-12','2027-01-07'),
        ]:
            self.assertEqual((entries[u]['s'],entries[u]['e']),(start,end))
        self.assertEqual(entries['বুয়েট (BUET)']['e'], '2027-01-07')
        self.assertEqual((entries['জাহাঙ্গীরনগর বিশ্ববিদ্যালয়']['s'], entries['জাহাঙ্গীরনগর বিশ্ববিদ্যালয়']['e']), ('2026-11-22', '2026-12-15'))
        self.assertIn('বিকাল ৫টা', entries['কুয়েট (KUET)']['end'])
        self.assertIn('বিকাল ৫টা', UNIS['KUET']['apply_end'])
        self.assertIn('দুপুর ১২টা', UNIS['JnU']['apply_window'])
        self.assertEqual(UNIS['KhU']['application_schedule']['start'], '2026-12-10T00:00:00+06:00')
        self.assertEqual(UNIS['AGRI']['exam_sort_date'], '2027-01-02')

    def test_render_filter_and_unknown_end(self):
        js = re.search(r'<script>\s*(var APPLICATIONS = .*?)</script>', CAL, re.S).group(1)
        stub = '''
const nodes={}; function node(id){return nodes[id] ||= {value:'',checked:false,innerHTML:'',children:[],appendChild(x){this.children.push(x)},addEventListener(){}}}
global.document={getElementById:node,createElement(){return {}}};
global.fetch=()=>Promise.resolve({ok:true,json:()=>Promise.resolve(JSON.parse(process.env.CALDATA))});
'''
        test = '''
if(!node('applications').innerHTML.includes('আবেদনের সময়সূচি'))throw Error('missing');
node('q').value='কুয়েট';render();if(!node('applications').innerHTML.includes('বিকাল ৫টা')||node('applications').innerHTML.includes('জগন্নাথ'))throw Error('search');
node('q').value='';node('uni').value='জগন্নাথ বিশ্ববিদ্যালয়';render();if(!node('applications').innerHTML.includes('দুপুর ১২টা')||node('applications').innerHTML.includes('কুয়েট'))throw Error('filter');
today=new Date(2028,0,1);node('uni').value='';node('hp').checked=true;render();if(node('applications').innerHTML.includes('বুয়েট')||node('applications').innerHTML.includes('কুয়েট'))throw Error('past');
'''
        import os
        env = dict(os.environ, CALDATA=(ROOT / 'data/calendar.json').read_text())
        subprocess.run(['node','-e',stub+js+'setImmediate(()=>{'+test+'});'],check=True,capture_output=True,text=True,env=env)

if __name__=='__main__':unittest.main()
