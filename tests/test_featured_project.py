import json
import random
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import featured_project as fp

NOW = datetime(2026, 12, 2, 10, tzinfo=timezone.utc)
LATER = NOW.replace(hour=11)
README = '''# Profile

## ⭐ Featured project · Winter build

<!-- SEASONAL_SECTION_NOTE:2 -->
*Building steadily, one feature at a time.*
<!-- /SEASONAL_SECTION_NOTE -->
- **Time Management Web Application** My main project.
  The project is actively evolving.

---

## Other section

- **Time Management Web Application** Do not modify this.
'''


def repo(name, **kwargs):
    return dict(name=name, owner={'login': fp.OWNER}, private=False, fork=False,
                archived=False, disabled=False, description='A & B < C', **kwargs)


class SpotlightTests(unittest.TestCase):
    def test_filter(self):
        rows = [repo('good'), repo('GOOD'), repo(fp.OWNER), repo('Classwork')]
        for key in ('private', 'fork', 'archived', 'disabled'):
            r = repo(key); r[key] = True; rows.append(r)
        r = repo('other'); r['owner'] = {'login': 'other'}; rows.append(r)
        rows.extend([repo('internal', visibility='internal'), repo('bad/name'), {}])
        self.assertEqual([p['name'].lower() for p in fp.eligible_projects(rows, {fp.OWNER.lower(), 'classwork'})], ['good'])

    def test_rotation(self):
        projects = fp.eligible_projects([repo('a'), repo('b')], set())
        old = {'name': 'a', 'hour': '2026-12-02T10'}
        self.assertEqual(fp.choose_project(projects, old, old['hour'])['name'], 'a')
        self.assertEqual(fp.choose_project(projects, old, '2026-12-02T11')['name'], 'b')
        self.assertEqual(fp.choose_project(projects[:1], old, '2026-12-02T11')['name'], 'a')
        self.assertIsNone(fp.choose_project([], old, old['hour']))

    def test_readme_scope_and_idempotence(self):
        p = {'name': 'a'}
        output = fp.update_readme(README, p)
        self.assertIn('](https://github.com/angeBiancamaria/a)', output)
        self.assertIn('**Time Management Web Application** Do not modify this.', output)
        self.assertIn('<!-- SEASONAL_SECTION_NOTE:2 -->', output)
        self.assertEqual(fp.update_readme(output, p), output)
        self.assertIn('](https://github.com/angeBiancamaria/b)', fp.update_readme(output, {'name': 'b'}))
        self.assertNotIn('https://github.com/angeBiancamaria/a', fp.update_readme(output, None))

    def test_bad_markers(self):
        for text in (README + fp.START, README + '\n' + fp.START + '\n' + fp.END, README.replace('Featured project', 'Missing project')):
            with self.assertRaises(ValueError):
                fp.update_readme(text, {'name': 'a'})

    def test_themes(self):
        for theme, headings in fp.SECTION_THEMES.items():
            text = README.replace('⭐ Featured project · Winter build', headings[2])
            self.assertEqual(fp.readme_theme(text, NOW), theme)
            svg = fp.render({'name': 'a', 'description': 'A & B < C'}, theme)
            self.assertIn(fp.PALETTES[theme][0], svg)
            ET.fromstring(svg)

    def test_long_and_unicode(self):
        text = '界' * 500 + '\x01 & < >'
        self.assertNotIn('\x01', fp.clean(text))
        p = fp.eligible_projects([dict(repo('W'*100), description=text)], set())[0]
        svg = fp.render(p, 'winter')
        ET.fromstring(svg)
        self.assertLessEqual(len(fp.wrap_description(text)), 4)
        self.assertIn('…', svg)
        self.assertIn('No project available', fp.render(None, 'winter'))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'config').mkdir()
        self.config([])
        (self.root / 'README.md').write_text(README, encoding='utf-8')

    def config(self, blacklist):
        (self.root / 'config/featured_projects.json').write_text(json.dumps({'blacklist': blacklist}), encoding='utf-8')

    def execute(self, now=NOW, fetch=None):
        fp.run(self.root, now, fetch or (lambda: [repo('a'), repo('b')]), random.Random(1))
        return json.loads((self.root / fp.CACHE).read_text(encoding='utf-8'))

    def test_run_cache_and_same_hour(self):
        first = self.execute()
        paths = ['README.md', fp.SVG, fp.CACHE]
        snapshot = [(self.root / p).read_bytes() for p in paths]
        self.assertEqual(first, self.execute())
        self.assertEqual(snapshot, [(self.root / p).read_bytes() for p in paths])
        self.assertNotEqual(first['name'], self.execute(LATER)['name'])
        self.assertEqual(set(first), {'name', 'schema', 'hour'})

    def test_blacklist_applies_same_hour(self):
        first = self.execute()
        self.config([first['name'].upper()])
        self.assertNotEqual(first['name'], self.execute()['name'])

    def test_api_failure(self):
        first = self.execute()
        def fail(): raise OSError('test')
        self.assertEqual(first, self.execute(LATER, fail))
        self.config([first['name']])
        self.assertIsNone(self.execute(LATER, fail)['name'])
        self.assertNotIn('https://github.com/angeBiancamaria/', (self.root / 'README.md').read_text(encoding='utf-8'))

    def test_empty_and_invalid_cache(self):
        self.execute()
        (self.root / fp.CACHE).write_text('invalid', encoding='utf-8')
        self.assertIsNone(self.execute(fetch=lambda: [])['name'])
        ET.parse(self.root / fp.SVG)

    def test_invalid_config(self):
        self.config(['https://github.com/example'])
        with self.assertRaises(ValueError): self.execute()
        self.assertEqual((self.root / 'README.md').read_text(encoding='utf-8'), README)


if __name__ == '__main__':
    unittest.main()
