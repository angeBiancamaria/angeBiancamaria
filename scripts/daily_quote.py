"""Render the latest published daily quote without changing its history."""
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from xml.sax.saxutils import escape
import re
import textwrap
from seasonal import PALETTES, theme_for

ROOT = Path(__file__).resolve().parents[1]

def main():
    entries = []
    for line in (ROOT / 'stats/quotes_history.txt').read_text(encoding='utf-8').splitlines():
        stamp, sep, quote = line.partition(' | ')
        if not sep or not quote.strip():
            continue
        try:
            entries.append((datetime.strptime(stamp, '%Y-%m-%d %H:%M'), quote.strip()))
        except ValueError:
            continue
    if not entries:
        raise ValueError('No valid quote history')
    published, quote = max(entries, key=lambda item: item[0])
    theme = theme_for(datetime.now(ZoneInfo('Europe/Paris')).date())
    accent, secondary, tint, _ = PALETTES[theme]
    count = Counter(q for _, q in entries)[quote]
    lines = textwrap.wrap(quote, width=52)
    h = max(190, 132 + 28 * len(lines))
    footer = h - 24
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="820" height="{h}" viewBox="0 0 820 {h}" role="img" aria-labelledby="title desc">',
        '<title id="title">Daily developer thought</title>', f'<desc id="desc">{escape(quote)}</desc>',
        f'<rect x="1" y="1" width="818" height="{h-2}" rx="17" fill="#0d1117" stroke="{accent}" stroke-opacity=".7"/>',
        f'<rect x="12" y="12" width="796" height="{h-24}" rx="12" fill="{tint}" opacity=".23"/>',
        '<g font-family="Arial, sans-serif">',
        f'<text x="28" y="33" font-size="14" font-weight="700" letter-spacing="1.5" fill="{accent}">DAILY DEVELOPER THOUGHT</text>',
        f'<text x="792" y="33" text-anchor="end" font-size="12" fill="#aab6c5">{published:%Y-%m-%d}</text>',
        '<path d="M28 48 H792" stroke="#30363d"/>',
        f'<text x="29" y="111" font-family="Georgia, serif" font-size="76" fill="{accent}">“</text>']
    for i, line in enumerate(lines):
        parts.append(f'<text x="86" y="{83+i*28}" font-size="21" font-weight="600" fill="#e6edf3">{escape(line)}</text>')
    parts.extend([f'<path d="M28 {footer-20} H792" stroke="#30363d"/>',
        f'<circle cx="33" cy="{footer-4}" r="4" fill="{secondary}"/>',
        f'<text x="46" y="{footer}" font-size="12" fill="#aab6c5">Daily rotation · {count} appearance(s)</text>',
        f'<text x="792" y="{footer}" text-anchor="end" font-size="12" fill="{accent}">{escape(theme.title())} Edition</text>', '</g></svg>'])
    readme = ROOT / 'README.md'
    text = readme.read_text(encoding='utf-8')
    pattern = r'(?m)^(📝 \*\*Daily thought\*\*)[ \t]*\n(?:[ \t]*\n)*(?:>[^\n]*(?:\n>[^\n]*)*|!\[Daily thought\]\(\./img/daily_quote\.svg\))'
    text, n = re.subn(pattern, lambda m: m.group(1)+'\n\n![Daily thought](./img/daily_quote.svg)', text, count=1)
    if n != 1:
        raise ValueError('Daily thought section not found; README unchanged')
    output = ROOT / 'img/daily_quote.svg'
    output.parent.mkdir(exist_ok=True)
    output.write_text('\n'.join(parts)+'\n', encoding='utf-8')
    readme.write_text(text, encoding='utf-8')

if __name__ == '__main__':
    main()
