"""Regression tests for the reporting and contact update."""
import sys, tempfile, unittest, json
from datetime import datetime, date, timezone
from pathlib import Path
from xml.etree import ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import profile_history as h
import profile_report as report
import quote_observatory as q
import seasonal
from test_quote_observatory import FIXTURE

class ReportUpgradeTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        (self.root/'stats').mkdir()
    def cache(self,stamp,calendar):
        h.atomic(self.root/'stats/developer_cards_cache.json',{'last_fresh_calendar_at':stamp,'calendar':calendar})
    def test_monthly_imports_verified_calendar_without_future_days(self):
        self.cache('2026-12-02T08:00:00Z',{'2026-11-29':2,'2026-11-30':3,'2026-12-02':4,'2026-12-03':99,'bad-date':5,'2026-11-28':-1})
        now=datetime(2026,12,2,12,tzinfo=timezone.utc)
        h.collect(self.root,'monthly',now)
        data=h.summary(self.root,'2026-11')['developer']
        self.assertEqual(data['calendar_days_verified'],2)
        self.assertEqual(data['contributions_on_verified_days'],5)
        self.assertEqual(data['month_end_streak'],2)
        self.assertTrue(data['month_end_streak_lower_bound'])
        self.assertFalse(h.rows(self.root,'contributions','2026-12')[0]['complete_day'])
        self.assertEqual(len(h.rows(self.root,'contributions','2026-12')),1)
    def test_calendar_recovery_does_not_replace_newer_data(self):
        self.cache('2026-12-02T08:00:00Z',{'2026-11-30':3})
        now=datetime(2026,12,2,12,tzinfo=timezone.utc)
        h.import_calendar(self.root,now)
        self.cache('2026-12-01T08:00:00Z',{'2026-11-30':0})
        h.import_calendar(self.root,now)
        self.assertEqual(h.rows(self.root,'contributions','2026-11')[0]['count'],3)
    def test_month_end_streak_crosses_months_and_stops_at_zero(self):
        events=[{'id':f'2026-10-{day:02d}','date':f'2026-10-{day:02d}','count':int(day!=29),'complete_day':True} for day in range(29,32)]
        events += [{'id':f'2026-11-{day:02d}','date':f'2026-11-{day:02d}','count':1,'complete_day':True} for day in range(1,31)]
        h.put(self.root,'contributions',events)
        self.assertEqual(h.month_end_streak(self.root,'2026-11'),(32,False))
    def test_buttons_migrate_and_preserve_links_for_every_theme(self):
        (self.root/'README.md').write_text(FIXTURE,encoding='utf-8')
        (self.root/'stats/quotes_history.txt').write_text('2026-11-01 07:00 | Example\n',encoding='utf-8')
        for theme in seasonal.PALETTES:
            q.run(self.root,date(2026,12,2),theme=theme)
            text=(self.root/'README.md').read_text(encoding='utf-8')
            self.assertEqual(q.get_contacts(text),('example@example.org','https://www.linkedin.com/in/example/'))
            self.assertIn('[![Email](./img/contact_email.svg)](mailto:example@example.org)',text)
            self.assertIn('[![LinkedIn](./img/contact_linkedin.svg)](https://www.linkedin.com/in/example/)',text)
            self.assertEqual(text.count(q.CS),1)
            for name in ['contact','contact_email','contact_linkedin']:
                path=self.root/'img'/f'{name}.svg';ET.parse(path);self.assertIn(seasonal.PALETTES[theme][0],path.read_text())
            q.run(self.root,date(2026,12,2),theme=theme)
            self.assertEqual(text,(self.root/'README.md').read_text(encoding='utf-8'))
    def test_summary_graphs_and_audit(self):
        h.put(self.root,'contributions',[{'id':'one','date':'2026-11-30','count':3,'complete_day':True}])
        h.put(self.root,'quote_delays',[{'id':'delay','date':'2026-11-30','recorded_local':'2026-11-30T19:17','delay_minutes':737,'usable':True}])
        data=h.summary(self.root,'2026-11')
        self.assertEqual(data['quote_delays']['top_delays'][0]['minutes'],737)
        for theme in seasonal.PALETTES:
            svg=report.full(data,theme);ET.fromstring(svg);self.assertIn('Daily contributions',svg);self.assertIn('737',svg)
        self.assertEqual(sum(r['events'] for r in h.audit(self.root)),2)
        self.assertEqual(sum(r['duplicates'] for r in h.audit(self.root)),0)
