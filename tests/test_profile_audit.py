"""Integration regression tests for the actual repository, with no network calls."""
import datetime as dt
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import seasonal
import recolor_profile
import publish_daily_quote as daily
import quote_observatory as obs
import developer_cards as dev

class AuditTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'repo'
        shutil.copytree(ROOT,self.root,ignore=shutil.ignore_patterns('.git','__pycache__'))

    def read(self,name): return (self.root/name).read_bytes()

    def test_all_modules_recolor_without_rotation_or_history_changes(self):
        protected=['stats/quotes_history.txt','stats/delay_log.txt','stats/developer_cards_cache.json','stats/featured_project_cache.json','img/monthly/2026-11.svg']
        protected=[p for p in protected if (self.root/p).exists()]
        before={p:self.read(p) for p in protected}
        readme=self.root/'README.md'
        for theme,palette in seasonal.PALETTES.items():
            subprocess.run([sys.executable,str(self.root/'scripts/seasonal.py'),'--theme',theme,'--date','2026-12-02'],check=True,capture_output=True)
            recolor_profile.run(self.root)
            subprocess.run([sys.executable,str(self.root/'scripts/developer_cards.py'),'--cached-only','--date','2026-12-02','--hour','12'],check=True,capture_output=True)
            for name in ['behind_the_code','developer_profile','learning_lab','technology_arsenal','daily_quote','quote_leaderboard','contact','monthly_latest','featured_project']:
                path=self.root/'img'/f'{name}.svg'
                if not path.exists():continue
                ET.parse(path)
                self.assertIn(palette[0],path.read_text(encoding='utf-8'),(theme,name))
            for name in dev.CARDS:
                path=self.root/'img/developer'/f'{name}.svg'
                ET.parse(path); self.assertIn(palette[0],path.read_text(encoding='utf-8'),(theme,name))
            self.assertEqual(before,{p:self.read(p) for p in protected})
            self.assertEqual(seasonal.active_theme(readme.read_text(encoding='utf-8')),theme)
        # Running the same recolor twice is byte-for-byte idempotent.
        before={p.relative_to(self.root):p.read_bytes() for p in (self.root/'img').rglob('*.svg')}
        recolor_profile.run(self.root)
        self.assertEqual(before,{p.relative_to(self.root):p.read_bytes() for p in (self.root/'img').rglob('*.svg')})

    def test_daily_same_day_and_delayed_schedule(self):
        history=self.root/'stats/quotes_history.txt'
        before=history.read_bytes(); now=dt.datetime(2027,1,1,1,7,tzinfo=dt.timezone.utc)
        delays=self.read('stats/delay_log.txt')
        daily.publish(self.root,now,True,random.Random(1))
        first=history.read_bytes()
        self.assertTrue(first.startswith(before));self.assertEqual(len(first.splitlines()),len(before.splitlines())+1)
        self.assertEqual(delays,self.read('stats/delay_log.txt')) # don't invent zero delay on a late overnight run
        daily.publish(self.root,now.replace(hour=15),True,random.Random(2))
        self.assertEqual(first,history.read_bytes())
        self.assertEqual(delays,self.read('stats/delay_log.txt'))

    def test_recover_missing_months_only_since_first_archive(self):
        path=self.root/'stats/quotes_history.txt'
        path.write_text('2026-10-01 07:00 | Before launch\n2026-11-02 07:00 | November\n2026-12-01 07:00 | December\n2027-01-03 07:00 | January\n',encoding='utf-8')
        (self.root/'stats/delay_log.txt').write_text('',encoding='utf-8')
        archives=self.root/'img/monthly'; archives.mkdir(exist_ok=True)
        for p in archives.glob('*.svg'):p.unlink()
        old=archives/'2026-11.svg';old.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
        before=old.read_bytes()
        obs.run(self.root,dt.date(2027,2,4),True)
        self.assertEqual(old.read_bytes(),before)
        self.assertEqual(obs.archive_keys(self.root),['2027-01','2026-12','2026-11'])

    def test_streak_missing_days_and_rolling_window(self):
        calendar={'2026-11-01':1,'2026-11-03':2,'2026-11-04':1,'2026-11-06':4,'2025-11-01':99}
        self.assertEqual(dev.streak_stats(calendar,dt.date(2026,11,4)),(2,2,4))

    def test_local_publication_guard(self):
        # On Windows, prefer Git for Windows Bash over the WSL launcher.
        candidates=[]
        if os.name=='nt':
            git=shutil.which('git')
            if git:
                candidates.extend(str(parent/'bin'/'bash.exe') for parent in Path(git).resolve().parents)
            for key in ('ProgramFiles','ProgramW6432','ProgramFiles(x86)','LOCALAPPDATA'):
                base=os.environ.get(key)
                if base:
                    candidates.extend(str(Path(base)/sub/'bin'/'bash.exe') for sub in ('Git','Programs/Git'))
        bash=shutil.which('bash')
        if bash:candidates.append(bash)
        env=dict(os.environ)
        for key in ('GITHUB_ACTIONS','GITHUB_REF','BASH_ENV','ENV'):
            env.pop(key,None)
        # Probe the interpreter separately; a missing/unusable Bash is an
        # environment limitation, not a successful publication-guard test.
        for candidate in dict.fromkeys(candidates):
            if not Path(candidate).is_file():continue
            try:
                probe=subprocess.run([candidate,'--noprofile','--norc','-c','exit 0'],capture_output=True,env=env,cwd=self.root,timeout=15)
            except (OSError,subprocess.TimeoutExpired):
                continue
            if probe.returncode!=0:continue
            # A relative POSIX path works with Git Bash on Windows and Linux.
            result=subprocess.run([candidate,'--noprofile','--norc','scripts/publish_profile.sh','quote'],capture_output=True,env=env,cwd=self.root,timeout=15)
            self.assertEqual(result.returncode,2,result.stderr.decode('utf-8',errors='replace'))
            self.assertIn(b'CI main checkout only',result.stderr)
            return
        self.skipTest('No usable Bash interpreter; install Git for Windows or run in Linux CI')

if __name__=='__main__':unittest.main()
