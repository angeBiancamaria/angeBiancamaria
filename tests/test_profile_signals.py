import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import profile_signals as signals
import profile_history as history
import profile_report as report
import quote_observatory as quotes
from seasonal import PALETTES


def sample():
    return {'schema':1,'source_sha':'a'*40,'observed_at':'2026-12-06T15:00:00+00:00',
            'tests':{'total':5,'passed':4,'failed':1,'skipped':0,'expected_failures':0,'success':False},
            'coverage':{'covered_lines':75,'statements':100,'percent':75.0,'scope':'scripts; in-process'},
            'ruff':{'rules':signals.RULES,'findings':2},'python':'3.12.0'}


class SignalsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        (self.root/'README.md').write_text('# Profile\n\n## 📫 Contact\n\n' + quotes.CS+'\n[![Email](./img/contact_email.svg)](mailto:example@example.org) [![LinkedIn](./img/contact_linkedin.svg)](https://www.linkedin.com/in/example/)\n'+quotes.CE+'\n\n## Snake\n',encoding='utf-8')
    def test_seasonal_render_and_live_badge(self):
        data=sample();history.atomic(self.root/signals.CACHE,data)
        for theme,palette in PALETTES.items():
            signals.render(self.root,theme)
            svg=(self.root/signals.IMAGE).read_text(encoding='utf-8');ET.fromstring(svg)
            self.assertIn(palette[0],svg); self.assertIn('75.0%',svg);self.assertIn('4/5',svg)
            text=(self.root/'README.md').read_text(encoding='utf-8')
            self.assertEqual(text.count(signals.START),1);self.assertIn('not unique visitors',text);self.assertEqual(text.count('komarev.com/ghpvc/'),1);self.assertNotIn('profile_reach.svg',text)
            self.assertEqual(parse_qs(urlparse(signals.views_badge(theme)).query)['color'],[palette[0][1:]])
            signals.render(self.root,theme);self.assertEqual(text,(self.root/'README.md').read_text(encoding='utf-8'))
    def test_history_idempotence_and_stale_measurement(self):
        data=sample();signals.publish(self.root,data);signals.publish(self.root,data)
        rows=history.rows(self.root,'quality','2026-12');self.assertEqual(len(rows),1)
        stale=dict(data,observed_at='2026-12-05T15:00:00+00:00',source_sha='b'*40)
        self.assertFalse(signals.publish(self.root,stale));self.assertEqual(history.read_json(self.root/signals.CACHE),data)
        summary=history.summary(self.root,'2026-12');self.assertEqual(summary['quality']['measurements'],1)
        svg=report.full(summary,'winter');ET.fromstring(svg);self.assertIn('Engineering quality',svg)
    def test_missing_linter_and_bad_counts(self):
        data=sample();data['ruff']['findings']=None
        self.assertIn('N/A',signals.card(data,'winter'))
        data['tests']['passed']=99
        with self.assertRaises(ValueError):signals.validate(data)
    def test_quote_rewrites_keep_signals_before_contact(self):
        signals.publish(self.root,sample());text=(self.root/'README.md').read_text(encoding='utf-8')
        email,linkedin=quotes.get_contacts(text)
        text=quotes.update_readme(text,email,linkedin,[])
        self.assertLess(text.index(quotes.QS),text.index(signals.START));self.assertLess(text.index(signals.END),text.index('## 📫 Contact'))
        self.assertEqual(text.count(signals.START),1)

if __name__=='__main__':unittest.main()
