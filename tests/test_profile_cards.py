import datetime as dt
import importlib
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import profile_cards as pc
import seasonal
from install_profile_cards import patch_seasonal,patch_workflow

NS={'s':'http://www.w3.org/2000/svg'}


def legacy_readme(theme='winter'):
    h=seasonal.SECTION_THEMES[theme]
    return f'''<a href="#"><img src="./img/seasonal/corsica_card_{theme}.svg"/></a>

I'm passionate about **creating things** — web applications, games, useful tools, and experimental projects.
I enjoy building, understanding systems, and improving them step by step.

---

📝 **Daily thought**

![Daily thought](./img/daily_quote.svg)

---

## {h[0]}
Goals

---

## {h[1]}
    const developer = {{
      name: "Ange"
    ;
---

## {h[2]}
<!-- FEATURED_PROJECT_START -->
[![Featured project](./img/featured_project.svg)](https://github.com/example/example)
<!-- FEATURED_PROJECT_END -->

---

## {h[3]}
<!-- SEASONAL_SECTION_NOTE:3 -->
*Learning.*
<!-- /SEASONAL_SECTION_NOTE -->
<table align="center"><tr><td>ruby</td></tr></table>

---

## {h[4]}
<!-- SEASONAL_SECTION_NOTE:4 -->
*Skills.*
<!-- /SEASONAL_SECTION_NOTE -->
***Skills :***

<table align="center"><div align="center">Frontend:</div></table>

<table align="center"><div align="center">Backend:</div></table>

---

## {h[5]}
![streak](./img/developer/streak.svg)

<!-- DEVELOPER_CARDS_V8_START -->
### Developer Observatory
![pulse](./img/developer/pulse.svg)
<!-- DEVELOPER_CARDS_V8_END -->

## 💬 Quote Observatory
![All-time quote leaderboard](./img/quote_leaderboard.svg)

## {h[6]}
![Contact](./img/contact.svg)

[Email](mailto:example@example.com) · [LinkedIn](https://www.linkedin.com/)

> *Creating, learning, and building things that matter.*

### 🐍 My contribution snake
snake
'''


class ProfileCardsTests(unittest.TestCase):
    def test_all_palettes_and_valid_xml(self):
        for theme,palette in seasonal.PALETTES.items():
            with self.subTest(theme=theme):
                cards=pc.render_all(ROOT,theme)
                self.assertEqual(set(cards),set(pc.NAMES))
                for name,svg in cards.items():
                    ET.fromstring(svg)
                    self.assertIn(palette[0],svg)
                    self.assertNotIn('<script',svg)
                    self.assertNotIn('<image',svg)

    def test_animation_keyframes(self):
        svg=ET.fromstring(pc.render_all(ROOT,'winter')['developer_profile'])
        anims=svg.findall('.//s:animate',NS)
        self.assertGreater(len(anims),10)
        for a in anims:
            vals=a.attrib['values'].split(';'); times=list(map(float,a.attrib['keyTimes'].split(';')))
            self.assertEqual(len(vals),len(times));self.assertEqual(times[0],0);self.assertEqual(times[-1],1)
            self.assertTrue(all(x<y for x,y in zip(times,times[1:])))
        self.assertIn('};',svg.find('s:desc',NS).text)

    def test_migration_preserves_other_modules(self):
        original=legacy_readme(); result=pc.migrate(original)
        for name in pc.NAMES:self.assertEqual(result.count(f'./img/{name}.svg'),1)
        self.assertNotIn('> *Creating, learning',result)
        self.assertNotIn('<table align="center">',result)
        for marker in ('📝 **Daily thought**','./img/featured_project.svg','./img/developer/streak.svg','./img/developer/pulse.svg','./img/quote_leaderboard.svg','./img/contact.svg','### 🐍 My contribution snake'):
            self.assertEqual(original.count(marker),result.count(marker))
        self.assertEqual(pc.migrate(result),result)

    def test_inline_intro(self):
        self.assertIn('behind_the_code.svg',pc.migrate(legacy_readme().replace('projects.\nI enjoy','projects. I enjoy')))

    def test_invalid_markers_and_missing_sections(self):
        with self.assertRaises(ValueError):pc.migrate('custom README')
        with self.assertRaises(ValueError):pc.migrate(legacy_readme()+'\n<!-- PROFILE_CARDS_START:behind_the_code -->')

    def test_seasonal_transitions(self):
        readme=pc.migrate(legacy_readme())
        for theme in seasonal.PALETTES:
            readme=seasonal.update_readme_sections(readme,theme)
            readme=pc.migrate(readme)
            self.assertEqual(pc.current_theme(readme),theme)
            self.assertEqual(readme.count('./img/technology_arsenal.svg'),1)
            self.assertIn('./img/featured_project.svg',readme)

    def test_installer_idempotent(self):
        s=(ROOT/'scripts/seasonal.py').read_text(encoding='utf-8'); w=(ROOT/'.github/workflows/seasonal.yml').read_text(encoding='utf-8')
        self.assertEqual(patch_seasonal(patch_seasonal(s)),patch_seasonal(s))
        self.assertEqual(patch_workflow(patch_workflow(w)),patch_workflow(w))
        with self.assertRaises(ValueError):patch_seasonal('unknown script')
        with self.assertRaises(ValueError):patch_workflow('unknown workflow')


if __name__=='__main__':unittest.main()
