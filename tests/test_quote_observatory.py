import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import quote_observatory as q
from seasonal import PALETTES

FIXTURE = '''# Profile
## 📊 GitHub Stats
<!-- DEVELOPER_CARDS_V8_START -->
Keep Developer Observatory
<!-- DEVELOPER_CARDS_V8_END -->

---

## 📫 Contact
- 📧 Email: example@example.org
- 💼 LinkedIn: https://www.linkedin.com/in/example/

---

> Keep closing note.

<!-- TOP_QUOTES_START -->
### 🏆 Top 3 Daily Quotes
![Top 3 Daily Quotes](./img/top_quotes.svg)
<!-- TOP_QUOTES_END -->

### 🐍 My contribution snake
Keep snake
'''

class QuoteObservatoryTests(unittest.TestCase):
    def test_move_and_idempotence(self):
        email, linkedin = q.get_contacts(FIXTURE)
        once = q.update_readme(FIXTURE, email, linkedin, ['2026-11','2026-10'])
        self.assertEqual(once, q.update_readme(once, *q.get_contacts(once), ['2026-11','2026-10']))
        self.assertLess(once.index(q.QS), once.index('## 📫 Contact'))
        self.assertNotIn(q.OS, once)
        self.assertIn('./img/quote_leaderboard.svg', once)
        self.assertNotIn('./img/top_quotes.svg', once)
        self.assertIn('Keep Developer Observatory', once)
        self.assertIn('Keep snake', once)
        self.assertIn('Keep closing note.', once)
        self.assertIn('[![Email](./img/contact_email.svg)](mailto:example@example.org)', once)
        self.assertIn('](./img/monthly/2026-11.svg)', once)

    def test_month_filter_and_ties(self):
        rows = [(datetime(2026,11,1), 'B'), (datetime(2026,11,2), 'A'), (datetime(2026,12,1), 'C')]
        stats = q.stats_for('2026-11', rows, [(datetime(2026,11,1),737)])
        self.assertEqual(stats['days'],2)
        self.assertEqual(stats['worst'],737)
        self.assertEqual(stats['top'], [('A',1),('B',1)])
        self.assertEqual(q.duration(737),'12h 17m')

    def test_all_themes_xml(self):
        rows = [(datetime(2026,11,1), 'A & B < C ' + 'long '*40)]
        stats = q.stats_for('2026-11', rows, [])
        for theme in PALETTES:
            for svg in (q.leaderboard(rows,theme),q.latest_card(stats,theme),q.full_report(stats,theme),q.contact_card('example@example.org','https://www.linkedin.com/in/example/',theme,Path('/nonexistent'))):
                ET.fromstring(svg)

    def test_archive_recovery_no_history_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); (root/'stats').mkdir(); (root/'README.md').write_text(FIXTURE,encoding='utf-8')
            history=root/'stats/quotes_history.txt'; history.write_text('2026-11-02 07:00 | Hello\n',encoding='utf-8')
            (root/'img/monthly').mkdir(parents=True); old=root/'img/monthly/2026-10.svg'; old.write_text('old',encoding='utf-8')
            q.run(root,date(2026,12,2),True)
            self.assertTrue((root/'img/monthly/2026-11.svg').exists())
            self.assertIn('ALL-TIME QUOTE LEADERBOARD', (root/'img/quote_leaderboard.svg').read_text())
            self.assertEqual(old.read_text(),'old')
            before={p:p.read_bytes() for p in root.rglob('*') if p.is_file()}
            q.run(root,date(2026,12,2),True)
            self.assertEqual(before,{p:p.read_bytes() for p in root.rglob('*') if p.is_file()})
            self.assertEqual(history.read_text(),'2026-11-02 07:00 | Hello\n')

    def test_missing_contact_rejected(self):
        with self.assertRaises(ValueError):
            q.get_contacts('# Custom profile')

if __name__ == '__main__':
    unittest.main()
