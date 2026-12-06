"""Exercise real generation, API failures and history on disposable fixtures."""
import collections
import datetime as dt
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import developer_cards as dev
import seasonal
import profile_history as hist
import profile_signals as signals
import install_profile_cards as installer
from test_profile_signals import sample

DAY=dt.date(2026,12,2)
STAMP='2026-12-02T10:00:00+00:00'

class QualityPaths(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        for name in ('config','scripts','img','stats','.github'):
            shutil.copytree(ROOT/name,self.root/name,ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copyfile(ROOT/'README.md',self.root/'README.md')
        self.out=self.root/'img/developer';self.cache=self.root/'stats/developer_cards_cache.json'
        self.repo={'name':'demo','pushed_at':'2026-12-01T10:00:00Z','stargazers_count':2,'private':False}
        self.calendar={'2026-12-01':2,'2026-12-02':1}
        self.runs=[{'status':'completed','conclusion':'success','run_started_at':STAMP,'updated_at':'2026-12-02T10:00:10+00:00'}, {'status':'completed','conclusion':'failure'}]

    def dev_main(self,*args):
        with patch.multiple(dev,ROOT=self.root,OUT=self.out,CACHE=self.cache), patch.object(sys,'argv',['developer_cards.py','--date',DAY.isoformat(),'--hour','12',*args]):
            dev.main()

    def test_seasonal_cli_all_themes_preserves_unrelated_sections(self):
        before=self.cache.read_bytes()
        for theme,palette in seasonal.PALETTES.items():
            with patch.object(seasonal,'ROOT',self.root),patch.object(sys,'argv',['seasonal.py','--theme',theme,'--date',DAY.isoformat()]):
                seasonal.main()
            text=(self.root/'README.md').read_text(encoding='utf-8')
            self.assertEqual(seasonal.active_theme(text,DAY),theme)
            self.assertIn('CONTACT_CARD_START',text)
            for name in ('corsica_card','my_goals'):
                path=self.root/'img/seasonal'/f'{name}_{theme}.svg';ET.parse(path);self.assertIn(palette[0],path.read_text(encoding='utf-8'))
        self.assertEqual(before,self.cache.read_bytes())

    def test_seasonal_error_and_legacy_labels(self):
        with self.assertRaises(ValueError):seasonal.decorate_svg('<svg/>','winter','test')
        with self.assertRaises(ValueError):seasonal.update_image_refs('unrelated','winter')
        text='\n'.join('## '+s for s in seasonal.SECTION_BASE)+'\n'
        text+='\n'.join(f'<div align="center">{s}</div>' for s in ['Frontend:','Backend:','framework/librairie:','Tools:'])
        self.assertIn('❄️ Frontend:',seasonal.update_readme_sections(text,'winter'))
        with self.assertRaises(ValueError):seasonal.update_readme_sections(text.replace('Tools:','Missing:'),'winter')
        self.assertIn(seasonal.BLOCK_START,seasonal.update_seasonal_text('<!-- Corsica location card -->','winter'))
        with self.assertRaises(ValueError):seasonal.update_seasonal_text('no anchor','winter')
        with patch.object(sys,'argv',['seasonal.py','--date','2026-01-09','--print-theme']),patch('sys.stdout',new_callable=io.StringIO) as out:
            seasonal.main();self.assertEqual(out.getvalue().strip(),'birthday')

    def test_developer_live_success_then_api_fallback(self):
        with patch.object(dev,'load_data',return_value=([self.repo],[('2026-12-01',2,'demo')],collections.Counter(Python=120),self.runs)),patch.object(dev,'contribution_calendar',return_value=self.calendar):
            self.dev_main('--theme','winter')
        data=json.loads(self.cache.read_text(encoding='utf-8'));self.assertEqual(data['calendar'],self.calendar)
        self.assertEqual(set(data['repos'][0]),{'name','pushed_at','stargazers_count'})
        def fail(api):
            api.errors.extend([f'users/{dev.USER}/repos failure',f'users/{dev.USER}/events/public failure','/languages failure','/actions/runs failure','GraphQL contribution calendar failure'])
            return [],[],collections.Counter(),[]
        with patch.object(dev,'load_data',side_effect=fail),patch.object(dev,'contribution_calendar',return_value={}):
            self.dev_main('--theme','winter')
        after=json.loads(self.cache.read_text(encoding='utf-8'));self.assertEqual(after['calendar'],self.calendar)
        self.assertEqual(after['repos'],data['repos']);self.assertEqual(after['last_fresh_calendar_at'],data['last_fresh_calendar_at'])
        for name in dev.CARDS:ET.parse(self.out/(name+'.svg'))
        self.assertIn('Cached GitHub data',(self.out/'streak.svg').read_text(encoding='utf-8'))

    def test_developer_offline_safety_and_empty_data(self):
        before=(self.out/'streak.svg').read_bytes()
        self.dev_main('--offline');self.assertEqual(before,(self.out/'streak.svg').read_bytes())
        self.cache.unlink()
        with self.assertRaises(SystemExit):self.dev_main('--cached-only')
        with patch.object(dev,'load_data',return_value=([],[],collections.Counter(),[])),patch.object(dev,'contribution_calendar',return_value={}):
            with self.assertRaises(SystemExit) as exc:self.dev_main()
            self.assertEqual(exc.exception.code,2)
        self.assertEqual(before,(self.out/'streak.svg').read_bytes())
        self.dev_main('--offline','--allow-preview-overwrite');self.assertIn('Streak data unavailable',(self.out/'streak.svg').read_text(encoding='utf-8'))
        self.dev_main('--self-test')

    def test_developer_tick_and_cached_recolor(self):
        with patch.object(dev,'load_data',return_value=([self.repo],[],collections.Counter(),self.runs)),patch.object(dev,'contribution_calendar',return_value=self.calendar):
            self.dev_main('--theme','winter')
        data=json.loads(self.cache.read_text(encoding='utf-8'));data.update(last_checked_at=STAMP,last_fresh_repos_at=STAMP,last_fresh_calendar_at=STAMP)
        self.cache.write_text(json.dumps(data),encoding='utf-8');before=self.cache.read_bytes()
        with patch.object(dev,'load_data',side_effect=AssertionError('unexpected network')):
            self.dev_main('--tick','--theme','winter');self.dev_main('--cached-only','--theme','halloween')
        self.assertEqual(before,self.cache.read_bytes());self.assertIn(seasonal.PALETTES['halloween'][0],(self.out/'streak.svg').read_text(encoding='utf-8'))

    def test_api_pagination_cache_and_error(self):
        api=dev.API();api.token='test-token'
        with patch.object(dev.urllib.request,'urlopen',side_effect=[io.BytesIO(json.dumps([{}]*100).encode()),io.BytesIO(b'[{"id": 2}]')]) as open_url:
            self.assertEqual(len(api.pages('sample')),101);self.assertEqual(len(api.pages('sample')),101);self.assertEqual(open_url.call_count,2)
        with patch.object(dev.urllib.request,'urlopen',side_effect=OSError('offline')):
            self.assertEqual(api.get('missing'),[]);self.assertTrue(api.errors)
        api.token='';self.assertEqual(dev.contribution_calendar(api,DAY),{})
        api.token='test-token'
        payload={'data':{'user':{'contributionsCollection':{'contributionCalendar':{'weeks':[{'contributionDays':[{'date':DAY.isoformat(),'contributionCount':3},{'date':'2026-12-03','contributionCount':9}]}]}}}}}
        with patch.object(dev.urllib.request,'urlopen',return_value=io.BytesIO(json.dumps(payload).encode())):
            self.assertEqual(dev.contribution_calendar(api,DAY),{DAY.isoformat():3})
        with patch.object(dev.urllib.request,'urlopen',return_value=io.BytesIO(b'{"errors":[{"message":"denied"}]}')):
            self.assertEqual(dev.contribution_calendar(api,DAY),{})

    def test_load_data_filters_private_and_aggregates(self):
        from unittest.mock import Mock
        api=Mock();api.pages.side_effect=[[self.repo,dict(self.repo,name='private',private=True),dict(self.repo,name=dev.USER)], [{'type':'PushEvent','created_at':STAMP,'payload':{'commits':[{}]},'repo':{'name':'demo'}},{'type':'WatchEvent'}]]
        api.get.side_effect=[{'Python':40,'invalid':'x'},{'workflow_runs':self.runs}]
        repos,pushes,languages,runs=dev.load_data(api)
        self.assertEqual(len(repos),2);self.assertEqual(pushes,[(DAY.isoformat(),1,'demo')]);self.assertEqual(languages,{'Python':40});self.assertEqual(runs,self.runs)

    def test_installer_reapply(self):
        installer.install(self.root)
        before=(self.root/'README.md').read_bytes();installer.install(self.root)
        self.assertEqual(before,(self.root/'README.md').read_bytes())

    def test_journal_collectors_and_workflow_error(self):
        now=dt.datetime(2026,12,2,12,tzinfo=dt.timezone.utc)
        self.cache.write_text(json.dumps({'last_fresh_calendar_at':STAMP,'last_fresh_repos_at':STAMP,'calendar':self.calendar,'repos':[self.repo],'languages':{'Python':40}}),encoding='utf-8')
        (self.out/'data.json').write_text(json.dumps({'theme':'winter','local_date':DAY.isoformat(),'quote':'hello','variant':'normal','achievements':[]}),encoding='utf-8')
        (self.root/'README.md').write_text('img/seasonal/corsica_card_winter.svg img/seasonal/my_goals_winter.svg',encoding='utf-8')
        (self.root/'stats/featured_project_cache.json').write_text(json.dumps({'name':'demo','hour':'2026-12-02T12'}),encoding='utf-8')
        for mode,module in [('developer','chaty'),('featured','featured_projects'),('seasonal','seasonal')]:
            hist.collect(self.root,mode,now,True);hist.collect(self.root,mode,now,True)
            self.assertTrue(hist.rows(self.root,module,'2026-12'))
        self.assertTrue(hist.rows(self.root,'developer','2026-12'))
        run={'id':998887,'status':'completed','created_at':STAMP,'updated_at':'2026-12-02T10:00:11+00:00','run_started_at':STAMP,'name':'Test','event':'schedule','conclusion':'success'}
        hist.workflow_records(self.root,lambda _: {'workflow_runs':[run,{},dict(run,id=998888,run_started_at='bad')]},now)
        records={r['id']:r for r in hist.rows(self.root,'workflow_runs','2026-12')}
        self.assertEqual(records['998887-1']['elapsed_seconds'],11);self.assertIsNone(records['998888-1']['elapsed_seconds'])
        def fail(_):raise OSError('offline')
        hist.workflow_records(self.root,fail,now)
        self.assertIn('998887-1',{r['id'] for r in hist.rows(self.root,'workflow_runs','2026-12')})

    def test_counter_header_and_branch_metric(self):
        data=sample();data['coverage']['branch']={'covered':8,'total':10,'percent':80.0}
        hist.atomic(self.root/signals.CACHE,data)
        for theme in seasonal.PALETTES:
            self.assertTrue(signals.render(self.root,theme));text=(self.root/'README.md').read_text(encoding='utf-8')
            self.assertEqual(text.count('komarev.com/ghpvc/'),1);self.assertLess(text.index(signals.VIEWS_START),text.index('SEASONAL_TEXT_START'))
            self.assertNotIn('profile_reach.svg',text);self.assertIn('80.0%',(self.root/signals.IMAGE).read_text(encoding='utf-8'))
            signals.render(self.root,theme);self.assertEqual(text,(self.root/'README.md').read_text(encoding='utf-8'))
        data['coverage']['branch']['percent']=90
        with self.assertRaises(ValueError):signals.validate(data)

    def test_cache_allowlist_and_malformed_sections(self):
        data=dev.sanitize_cache({'repos':[{'name':'ok','stargazers_count':None,'secret':'do not persist'}, {'name':'private','private':True}, {}], 'runs':None,'pushes':None,'languages':{'Python':30,'bad':-4,'boolean':True},'calendar':{'bad':1,'2026-12-01':2,'2026-12-02':-1}})
        self.assertEqual(data['repos'],[{'name':'ok','pushed_at':None,'stargazers_count':0}]);self.assertEqual(data['runs'],[])
        self.assertEqual(data['languages'],{'Python':30});self.assertEqual(data['calendar'],{'2026-12-01':2})
        self.assertEqual(dev.sanitize_cache(None),{})
        with patch.object(dev,'CACHE',self.cache):
            self.cache.write_text('broken',encoding='utf-8');self.assertEqual(dev.cache_read(),{})
            self.cache.write_text(json.dumps({'schema':1,'user':dev.USER,'repos':None,'calendar':None}),encoding='utf-8');self.assertEqual(dev.cache_read()['repos'],[])

    def test_graphql_invalid_count_is_rejected(self):
        api=dev.API();api.token='test-token'
        payload={'data':{'user':{'contributionsCollection':{'contributionCalendar':{'weeks':[{'contributionDays':[{'date':DAY.isoformat(),'contributionCount':-1}]}]}}}}}
        with patch.object(dev.urllib.request,'urlopen',return_value=io.BytesIO(json.dumps(payload).encode())):
            self.assertEqual(dev.contribution_calendar(api,DAY),{})
        self.assertTrue(api.errors)

    def test_seasonal_no_rewrite_when_unchanged(self):
        with patch.object(seasonal,'ROOT',self.root),patch.object(sys,'argv',['seasonal.py','--theme','winter','--date',DAY.isoformat()]):
            seasonal.main();paths=list((self.root/'img/seasonal').glob('*.svg'))+[self.root/'README.md']
            before={p:p.stat().st_mtime_ns for p in paths};seasonal.main()
            self.assertEqual(before,{p:p.stat().st_mtime_ns for p in paths})

    def test_bad_quality_percentage_and_gate(self):
        data=sample();data['coverage']['percent']=99
        with self.assertRaises(ValueError):signals.validate(data)
        data=sample();data['tests'].update(total=5,passed=5,failed=0,success=True)
        path=self.root/'quality.json'
        for findings,expected in [(2,1),(None,1),(0,0)]:
            data['ruff']['findings']=findings;hist.atomic(path,data)
            with patch.object(sys,'argv',['profile_signals.py','gate','--input',str(path)]):
                with self.assertRaises(SystemExit) as exc:signals.main()
                self.assertEqual(exc.exception.code,expected)

    def test_featured_api_and_daily_errors(self):
        import featured_project as fp
        import daily_quote as daily
        with patch.object(fp,'urlopen',side_effect=[io.BytesIO(json.dumps([{}]*100).encode()),io.BytesIO(b'[]')]):
            self.assertEqual(len(fp.fetch_repositories()),100)
        with patch.object(fp,'urlopen',return_value=io.BytesIO(b'{}')):
            with self.assertRaises(ValueError):fp.fetch_repositories()
        p=self.root/'stats/quotes_history.txt';p.write_text('invalid\n2026-12-02 07:00 | A & B\n',encoding='utf-8')
        daily.run(self.root,'winter');ET.parse(self.root/'img/daily_quote.svg')
        p.write_text('invalid\n',encoding='utf-8')
        with self.assertRaises(ValueError):daily.run(self.root,'winter')
        p.write_text('2026-12-02 07:00 | A\n',encoding='utf-8');(self.root/'README.md').write_text('unrelated',encoding='utf-8')
        with self.assertRaises(ValueError):daily.run(self.root,'winter')

    def test_audit_read_only_and_malformed_workflow_rows(self):
        now=dt.datetime(2026,12,2,12,tzinfo=dt.timezone.utc)
        run={'id':998887,'status':'completed','created_at':STAMP,'updated_at':None,'run_started_at':STAMP,'name':'Test','event':'schedule','conclusion':'success'}
        hist.workflow_records(self.root,lambda _: {'workflow_runs':[None,dict(run,created_at='bad'),dict(run,created_at=123),run]},now)
        records={r['id']:r for r in hist.rows(self.root,'workflow_runs','2026-12')}
        self.assertIn('998887-1',records);self.assertIsNone(records['998887-1']['elapsed_seconds'])
        before={p:p.read_bytes() for p in (self.root/'stats').rglob('*.json')}
        with patch('sys.stdout',new_callable=io.StringIO) as out:
            self.assertEqual(hist.main(['audit'],self.root),0)
            self.assertGreater(json.loads(out.getvalue())['events'],0)
        self.assertEqual(before,{p:p.read_bytes() for p in (self.root/'stats').rglob('*.json')})
        journal=hist.month_path(self.root,'workflow_runs','2026-12');data=hist.read_json(journal);data['events'].append(data['events'][0]);hist.atomic(journal,data)
        with patch('sys.stdout',new_callable=io.StringIO):self.assertEqual(hist.main(['audit'],self.root),1)

    def test_monthly_all_observation_types(self):
        import profile_report as report
        now=dt.datetime(2026,12,2,12,tzinfo=dt.timezone.utc)
        date='2026-11-30'
        hist.put(self.root,'developer',[{'id':date,'date':date,'public_repositories':4,'stars':2,'xp':100}])
        hist.put(self.root,'chaty',[{'id':'qa','date':date,'variant':'cheapy','quote':'Sample'}])
        hist.put(self.root,'featured_projects',[{'id':'qa','date':date,'repository':'demo'}])
        hist.put(self.root,'seasonal',[{'id':date,'date':date,'theme':'autumn'}])
        hist.put(self.root,'contributions',[{'id':date,'date':date,'count':0,'complete_day':True,'verified_at':STAMP}])
        hist.put(self.root,'quality',[{'id':'b'*40,'date':date,**sample()}])
        hist.put(self.root,'workflow_runs',[{'id':'qa','date':date,'workflow':'Example','conclusion':'cancelled','elapsed_seconds':10}])
        summary=hist.summary(self.root,'2026-11')
        svg=report.full(summary,'autumn',hist.summary(self.root,'2026-10'));ET.fromstring(svg)
        for label in ('Latest repository snapshot','Engineering quality','Chaty &amp; Cheapy','Example','Previous month comparison'):
            self.assertIn(label,svg)
        self.assertIn('demo',svg)

if __name__=='__main__':unittest.main()
