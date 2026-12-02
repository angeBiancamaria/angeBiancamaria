#!/usr/bin/env python3
"""Hourly public project spotlight. No dependency on Developer Cards or its cache."""
from __future__ import annotations

import json
import os
import random
import re
import textwrap
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from seasonal import PALETTES, SECTION_THEMES, theme_for, active_theme

ROOT = Path(__file__).resolve().parents[1]
OWNER = 'angeBiancamaria'
START = '<!-- FEATURED_PROJECT_START -->'
END = '<!-- FEATURED_PROJECT_END -->'
CACHE = Path('stats/featured_project_cache.json')
SVG = Path('img/featured_project.svg')
NAME = re.compile(r'[A-Za-z0-9_.-]{1,100}\Z')


def clean(value: str) -> str:
    """Normalize whitespace and exclude invalid XML 1.0 codepoints."""
    return ' '.join(''.join(c for c in value if c in '\t\n\r' or 32 <= ord(c) <= 0xD7FF or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF).split())


def valid_name(value):
    return isinstance(value, str) and NAME.fullmatch(value) and value not in ('.', '..')


def load_blacklist(root):
    config = json.loads((root / 'config/featured_projects.json').read_text(encoding='utf-8'))
    items = config.get('blacklist') if isinstance(config, dict) else None
    if not isinstance(items, list) or not all(isinstance(s, str) and valid_name(s.strip()) for s in items):
        raise ValueError('blacklist must be an array of repository names (without owner or URL)')
    return {s.strip().casefold() for s in items} | {OWNER.casefold()}


def eligible_projects(repos, blacklist):
    projects = {}
    for r in repos:
        if not isinstance(r, dict):
            continue
        name = r.get('name')
        owner = r.get('owner')
        if (not valid_name(name) or name.casefold() in blacklist
                or not isinstance(owner, dict) or str(owner.get('login', '')).casefold() != OWNER.casefold()
                or r.get('private') is not False or r.get('visibility', 'public') != 'public'
                or any(r.get(k) for k in ('fork', 'archived', 'disabled'))):
            continue
        description = r.get('description')
        projects[name.casefold()] = {'name': name, 'description': clean(description)[:500] if isinstance(description, str) else ''}
    return list(projects.values())


def fetch_repositories():
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'featured-project', 'X-GitHub-Api-Version': '2022-11-28'}
    token = os.environ.get('GITHUB_TOKEN')
    if token:
        headers['Authorization'] = f'Bearer {token}'
    repos = []
    for page in range(1, 101):
        url = f'https://api.github.com/users/{OWNER}/repos?type=owner&per_page=100&page={page}'
        with urlopen(Request(url, headers=headers), timeout=15) as response:
            batch = json.load(response)
        if not isinstance(batch, list):
            raise ValueError('Unexpected API response')
        repos.extend(batch)
        if len(batch) < 100:
            return repos
    raise ValueError('Repository pagination limit exceeded')


def read_cache(path):
    try:
        obj = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(obj, dict) or not valid_name(obj.get('name')) or not isinstance(obj.get('hour'), str):
            return {}
        return {'name': obj['name'], 'hour': obj['hour']}
    except (OSError, ValueError):
        return {}


def choose_project(projects, previous, hour, rng=random):
    if not projects:
        return None
    last = next((p for p in projects if p['name'].casefold() == str(previous.get('name', '')).casefold()), None)
    if last and previous.get('hour') == hour:
        return last
    choices = [p for p in projects if p != last] or projects
    return rng.choice(choices)


def featured_bounds(text):
    headings = list(re.finditer(r'(?m)^##[ \t]+[^\n]+$', text))
    matches = [i for i, h in enumerate(headings) if re.search(r'\bFeatured Project\b', h.group(), re.I)]
    if len(matches) != 1:
        raise ValueError('Expected exactly one Featured Project H2; README left unchanged')
    i = matches[0]
    return headings[i].end(), headings[i+1].start() if i+1 < len(headings) else len(text)


def readme_theme(text, now):
    a, _ = featured_bounds(text)
    heading = text[:a].splitlines()[-1].removeprefix('## ').strip()
    return next((t for t, headings in SECTION_THEMES.items() if headings[2] == heading), active_theme(text, now.astimezone(ZoneInfo('Europe/Paris')).date()))


def update_readme(text, project):
    a, b = featured_bounds(text)
    section = text[a:b]
    image = '![Featured project](./img/featured_project.svg)'
    if project:
        image = f'[{image}](https://github.com/{OWNER}/{quote(project["name"], safe="")})'
    block = f'{START}\n{image}\n{END}'
    if START in text or END in text:
        if text.count(START) != 1 or text.count(END) != 1 or START not in section or END not in section or section.index(START) > section.index(END):
            raise ValueError('Invalid Featured Project markers; README left unchanged')
        first = section.index(START)
        last = section.index(END) + len(END)
        section = section[:first] + block + section[last:]
    else:
        # Only migrate the known legacy bullet, within its own section.
        pattern = r'(?m)^[ \t]*[-*][ \t]+\*\*Time Management Web Application\*\*[^\n]*(?:\n[ \t]+[^\n]+)*'
        section, n = re.subn(pattern, lambda _: '\n' + block, section)
        if n != 1:
            raise ValueError('Legacy project not found; insert the two Featured Project markers inside its section')
    return text[:a] + section + text[b:]


def wrap_description(text):
    lines = textwrap.wrap(clean(text), width=48, break_long_words=True, break_on_hyphens=False) or ['Explore this project on GitHub.']
    return lines if len(lines) <= 4 else lines[:3] + [lines[3][:45].rstrip() + '…']


def render(project, theme):
    accent, secondary, tint, _ = PALETTES[theme]
    name = project['name'] if project else 'No project available'
    description = project['description'] if project else 'No eligible public repository could be selected.'
    lines = wrap_description(description)
    shown_name = name if len(name) <= 37 else name[:34] + '…'
    # Conservative font size and length bounds keep long names and wide Unicode inside the card.
    font_size = min(26, int(610 / max(1, len(shown_name))))
    metadata_y = 140 + 22 * len(lines)
    divider_y = metadata_y + 20
    h = divider_y + 45
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="820" height="{h}" viewBox="0 0 820 {h}" role="img" aria-labelledby="title desc">',
        f'<title id="title">Featured project: {escape(name)}</title>',
        f'<desc id="desc">{escape(description or "Public GitHub repository")}</desc>',
        f'<rect x="1" y="1" width="818" height="{h-2}" rx="17" fill="#0d1117" stroke="{accent}"/>',
        f'<rect x="12" y="12" width="796" height="{h-24}" rx="12" fill="{tint}" opacity=".23"/>',
        '<g font-family="Arial,sans-serif">',
        f'<text x="28" y="34" fill="{accent}" font-size="14" font-weight="700" letter-spacing="1.5">★ FEATURED PROJECT</text>',
        '<text x="792" y="34" text-anchor="end" fill="#aab6c5" font-size="12">Hourly spotlight</text>',
        '<path d="M28 49 H792" stroke="#30363d"/>',
        f'<rect x="28" y="68" width="60" height="60" rx="12" fill="{tint}" stroke="{accent}" stroke-opacity=".5"/>',
        f'<path d="M47 83 H69 V113 H47 Q42 113 42 108 V88 Q42 83 47 83 Z M47 106 H69 M48 90 H60" fill="none" stroke="{accent}" stroke-width="2.5" stroke-linejoin="round"/>',
        f'<text x="108" y="91" fill="#e6edf3" font-size="{font_size}" font-weight="700">{escape(shown_name)}</text>',
    ]
    for i, line in enumerate(lines):
        # 48 characters at 14px: even full-width glyphs stay within 684px.
        parts.append(f'<text x="108" y="{119+i*22}" fill="#aab6c5" font-size="14">{escape(line)}</text>')
    label = 'Public repository' if project else 'Spotlight unavailable'
    parts.extend([
        f'<text x="108" y="{metadata_y}" fill="{secondary}" font-size="12">{label} · {escape(theme.title())} Edition</text>',
        f'<path d="M28 {divider_y} H792" stroke="#30363d"/>',
        f'<text x="28" y="{h-20}" fill="#aab6c5" font-size="12">Discover my projects, one repository at a time.</text>',
        f'<text x="792" y="{h-20}" text-anchor="end" fill="{accent}" font-size="13">{"View repository ↗" if project else "Check back later"}</text>',
        '</g></svg>',
    ])
    return '\n'.join(parts) + '\n'


def write_changed(path, content):
    if path.exists() and path.read_text(encoding='utf-8') == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(content, encoding='utf-8')
    tmp.replace(path)


def recolor(root=ROOT, theme=None):
    """Repaint the published spotlight without selecting a new repository."""
    from xml.etree import ElementTree as ET
    readme = (root / 'README.md').read_text(encoding='utf-8')
    theme = theme or active_theme(readme)
    old = read_cache(root / CACHE)
    if not (root / SVG).is_file():
        return
    if old and old['name'].casefold() not in load_blacklist(root):
        svg = ET.parse(root / SVG).getroot()
        ns = '{http://www.w3.org/2000/svg}'
        if svg.findtext(ns+'title') != 'Featured project: '+old['name']:
            raise ValueError('Spotlight cache and SVG disagree; run Featured Project')
        description = svg.findtext(ns+'desc') or ''
        if description == 'Public GitHub repository': description = ''
        project = {'name': old['name'], 'description': description}
    else:
        project = None
    write_changed(root / SVG, render(project, theme))
    write_changed(root / 'README.md', update_readme(readme, project))


def run(root=ROOT, now=None, fetch=fetch_repositories, rng=random):
    now = now or datetime.now(timezone.utc)
    hour = now.astimezone(timezone.utc).strftime('%Y-%m-%dT%H')
    blacklist = load_blacklist(root)
    old = read_cache(root / CACHE)
    readme = (root / 'README.md').read_text(encoding='utf-8')
    theme = readme_theme(readme, now)
    try:
        projects = eligible_projects(fetch(), blacklist)
    except (OSError, ValueError) as exc:
        # Keep the last known public card on temporary failure, unless it is now excluded.
        # Public visibility cannot be rechecked while the API is unavailable.
        if (old and old['name'].casefold() not in blacklist and (root / SVG).is_file()
                and update_readme(readme, old) == readme):
            recolor(root, theme)
            print(f'API unavailable ({type(exc).__name__}); preserving last published spotlight')
            return
        print(f'API unavailable ({type(exc).__name__}); no usable previous spotlight')
        projects = []
    project = choose_project(projects, old, hour, rng)
    updated = update_readme(readme, project)
    svg = render(project, theme)
    snapshot = {'schema': 2, 'name': project['name'], 'hour': hour} if project else {'schema': 2, 'name': None, 'hour': hour}
    write_changed(root / SVG, svg)
    write_changed(root / CACHE, json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n')
    write_changed(root / 'README.md', updated)
    print(f'Spotlight: {project["name"] if project else "none"} ({theme}, {hour} UTC)')


if __name__ == '__main__':
    run()
