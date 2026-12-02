import sys, tempfile, unittest, json, shutil
from pathlib import Path
from datetime import datetime, date, timezone
from xml.etree import ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import profile_history as h
import profile_report as report
import quote_observatory as q
import seasonal

class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        (self.root/'stats').mkdir()
    def test_import_idempotent_and_preserves_legacy(self):
        p=self.root/'stats/quotes_history.txt';p.write_text('2026-11-02 07:00 | A & B\n2026-11-02 07:00 | A & B\ninvalid\n',encoding='utf-8')
        d=self.root/'stats/delay_log.txt';d.write_text('2026-11-02 07:00 | Delay: -1 min\n2026-11-03 08:00 | Delay: 60 min\n')
        before=p.read_bytes(),d.read_bytes()
        h.import_legacy(self.root);h.summaries(self.root)
        snap={x:x.read_bytes() for x in self.root.rglob('*.json')}
        h.import_legacy(self.root);h.summaries(self.root)
        self.assertEqual(snap,{x:x.read_bytes() for x in self.root.rglob('*.json')});self.assertEqual(before,(p.read_bytes(),d.read_bytes()))
        data=h.summary(self.root,'2026-11');self.assertEqual(data['quotes']['published'],2);self.assertEqual(data['quotes']['days'],1);self.assertEqual(data['quote_delays']['worst_minutes'],60);self.assertEqual(data['quote_delays']['legacy_negative_excluded'],1)
    def test_hourly_first_sample_and_calendar_updates(self):
        event={'id':'slot','date':'2026-12-02','variant':'normal','quote':'A'}
        h.put(self.root,'chaty',[event]);h.put(self.root,'chaty',[dict(event,variant='cheapy')]);self.assertEqual(h.rows(self.root,'chaty','2026-12'),[event])
        c={'id':'2026-12-02','date':'2026-12-02','count':1,'complete_day':False,'verified_at':'a'}
        h.put(self.root,'contributions',[c]);h.put(self.root,'contributions',[dict(c,count=2,complete_day=True,verified_at='b')]);self.assertEqual(h.summary(self.root,'2026-12')['developer']['contributions_on_verified_days'],2)
    def test_workflow_projection_and_dedup(self):
        row={'id':42,'name':'Test','event':'schedule','status':'completed','conclusion':'success','created_at':'2026-12-02T08:00:00Z','run_started_at':'2026-12-02T08:00:01Z','updated_at':'2026-12-02T08:00:11Z','head_commit':{'author':{'email':'private@example.org'}}}
        for _ in range(2):h.workflow_records(self.root,lambda query:{'workflow_runs':[row]},datetime(2026,12,2,tzinfo=timezone.utc))
        records=h.rows(self.root,'workflow_runs','2026-12');self.assertEqual(len(records),1);self.assertNotIn('private@example.org',json.dumps(records));self.assertEqual(records[0]['elapsed_seconds'],10)
    def test_report_and_readme_idempotent(self):
        (self.root/'README.md').write_text('# Test\n\n'+q.QS+'\n## Quote Observatory\n\n![All-time quote leaderboard](./img/quote_leaderboard.svg)\n'+q.QE+'\n\n## Contact\nKeep this\n',encoding='utf-8')
        h.put(self.root,'daily_quotes',[{'id':'one','date':'2026-11-02','quote':'A & B'}]);h.summaries(self.root)
        report.run(self.root,date(2026,12,2),True)
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        report.run(self.root,date(2026,12,2),True)
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertIn('Keep this',(self.root/'README.md').read_text(encoding='utf-8'))
        for theme in seasonal.PALETTES:
            data=h.summary(self.root,'2026-11');ET.fromstring(report.latest(data,theme));ET.fromstring(report.full(data,theme))
    def test_preview_not_counted(self):
        h.collect(self.root,'seasonal',datetime(2026,12,2,tzinfo=timezone.utc),scheduled=True,preview=True)
        self.assertEqual(h.rows(self.root,'seasonal','2026-12'),[])
