"""Render quote statistics, monthly archives and a contact card without API calls."""
from __future__ import annotations
import argparse
import base64
import calendar
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
import re
import textwrap
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo
from seasonal import PALETTES, SECTION_THEMES, theme_for, active_theme

ROOT = Path(__file__).resolve().parents[1]
QS, QE = '<!-- QUOTE_OBSERVATORY_START -->', '<!-- QUOTE_OBSERVATORY_END -->'
CS, CE = '<!-- CONTACT_CARD_START -->', '<!-- CONTACT_CARD_END -->'
OS, OE = '<!-- TOP_QUOTES_START -->', '<!-- TOP_QUOTES_END -->'
MEDALS = ['#f2cc60', '#c9d1d9', '#d2995f']
WHITE, MUTED, PANEL = '#e6edf3', '#aab6c5', '#161e29'


def read_entries(path):
    result = []
    if not path.exists():
        return result
    for line in path.read_text(encoding='utf-8').splitlines():
        stamp, sep, value = line.partition(' | ')
        if not sep or not value.strip():
            continue
        try:
            result.append((datetime.strptime(stamp.strip(), '%Y-%m-%d %H:%M'), value.strip()))
        except ValueError:
            continue
    return result


def read_delays(path):
    result = []
    for stamp, value in read_entries(path):
        m = re.fullmatch(r'Delay:\s*(\d+)\s*min', value)
        if m:
            result.append((stamp, int(m[1])))
    return result


def rank(entries):
    return sorted(Counter(q for _, q in entries).items(), key=lambda item: (-item[1], item[0].casefold(), item[0]))[:3]


def stats_for(key, entries, delays):
    y, m = map(int, key.split('-'))
    quotes = [(d, q) for d, q in entries if d.strftime('%Y-%m') == key]
    lag = [(d, v) for d, v in delays if d.strftime('%Y-%m') == key]
    return dict(key=key, label=f'{calendar.month_name[m]} {y}', total=len(quotes),
                days=len({d.date() for d, _ in quotes}), unique=len({q for _, q in quotes}),
                days_in_month=calendar.monthrange(y, m)[1], delays=len(lag),
                worst=max((v for _, v in lag), default=None), top=rank(quotes),
                top_delays=sorted(lag, key=lambda x: (-x[1], x[0]))[:5])


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding='utf-8') != content:
        path.write_text(content, encoding='utf-8')


class Card:
    def __init__(self, h, theme, title, right='', description=''):
        self.h = h
        self.accent, self.secondary, tint, _ = PALETTES[theme]
        self.p = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="820" height="{h}" viewBox="0 0 820 {h}" role="img" aria-labelledby="title desc">',
                  f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description or title)}</desc>',
                  f'<rect x="1" y="1" width="818" height="{h-2}" rx="17" fill="#0d1117" stroke="{self.accent}"/>',
                  f'<rect x="12" y="12" width="796" height="{h-24}" rx="12" fill="{tint}" opacity=".23"/>', '<g font-family="Arial,sans-serif">']
        self.text(28, 33, title, 14, self.accent, bold=True)
        self.text(792, 33, right, 12, MUTED, end=True)
        self.line(48)

    def text(self, x, y, value, size=14, color=WHITE, bold=False, end=False):
        self.p.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{700 if bold else 400}" text-anchor="{"end" if end else "start"}">{escape(str(value))}</text>')

    def rect(self, x, y, w, h, fill=PANEL, r=8):
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"/>')

    def line(self, y):
        self.p.append(f'<path d="M28 {y} H792" stroke="#30363d"/>')

    def footer(self, left, right):
        self.line(self.h-40)
        self.text(28, self.h-18, left, 11, MUTED)
        self.text(792, self.h-18, right, 11, self.accent, end=True)

    def finish(self):
        return '\n'.join(self.p + ['</g></svg>'])+'\n'


def wrap(value, width=65):
    return textwrap.wrap(value, width=width, break_long_words=True, break_on_hyphens=False) or ['']


def quote_rows(c, rows, y):
    if not rows:
        c.text(38, y+28, 'No quote history available.', 14, MUTED)
        return y+55
    max_count = max(n for _, n in rows)
    previous, shown_rank = None, 0
    for i, (q, n) in enumerate(rows, 1):
        if n != previous:
            shown_rank = i
        previous = n
        color = MEDALS[shown_rank-1]
        lines = wrap(q, 67)
        h = 38 + 18*len(lines)
        c.rect(28, y, 764, h)
        c.p.append(f'<circle cx="52" cy="{y+22}" r="13" fill="{color}"/>')
        c.text(48, y+27, shown_rank, 13, '#0d1117', True)
        for j, line in enumerate(lines):
            c.text(76, y+20+j*18, line, 14, WHITE, True)
        c.text(775, y+22, f'{n}×', 15, color, True, True)
        c.rect(76, y+h-13, 690, 5, '#263241', 2)
        c.rect(76, y+h-13, max(3, round(690*n/max_count)), 5, color, 2)
        y += h+8
    return y


def rows_height(rows):
    return sum(46+18*len(wrap(q, 67)) for q, _ in rows) if rows else 55


def leaderboard(entries, theme):
    rows = rank(entries)
    c = Card(65+rows_height(rows)+45, theme, 'ALL-TIME QUOTE LEADERBOARD', 'Hall of Fame')
    quote_rows(c, rows, 65)
    c.footer('Lifetime quote statistics · ties share a rank', theme.title()+' Edition')
    return c.finish()


def duration(v):
    return 'N/A' if v is None else f'{v//60}h {v%60:02d}m'


def metric_cards(c, stats, y):
    values = [(f"{stats['days']}/{stats['days_in_month']}", 'Days covered'), (str(stats['unique']), 'Unique quotes'),
              (f"{100*stats['days']/stats['days_in_month']:.1f}%", 'Consistency'), (duration(stats['worst']), 'Worst delay')]
    for i, (value, label) in enumerate(values):
        x = 28+i*194
        c.rect(x, y, 182, 76)
        c.text(x+12, y+32, value, 23, MEDALS[2] if i==3 else c.accent, True)
        c.text(x+12, y+56, label, 12, MUTED)


def latest_card(stats, theme):
    c = Card(248, theme, 'MONTHLY SUMMARY', 'Latest report')
    c.text(28, 82, stats['label'], 23, WHITE, True)
    metric_cards(c, stats, 98)
    c.text(28, 195, f"{stats['total']} quotes published · {stats['delays']} delay records", 12, MUTED)
    c.footer('Open the card to view the complete report', 'Monthly archives ↗')
    return c.finish()


def full_report(stats, theme):
    rows = stats['top']
    delay_y = 222+rows_height(rows)
    h = delay_y+65+max(1,len(stats['top_delays']))*39+55
    c = Card(h, theme, 'MONTHLY GITHUB QUOTE REPORT', stats['label'])
    c.text(28, 82, stats['label'], 23, WHITE, True)
    metric_cards(c, stats, 98)
    c.text(28, 195, f"{stats['total']} quotes published · {stats['delays']} delay records", 12, MUTED)
    c.text(28, 217, 'Top 3 most-used quotes', 15, WHITE, True)
    quote_rows(c, rows, 229)
    c.text(28, delay_y+28, 'Top 5 GitHub Actions delays', 17, WHITE, True)
    c.text(28, delay_y+48, 'Recorded delays relative to the publication target in effect at the time', 12, MUTED)
    y = delay_y+65
    for i, (stamp, delay) in enumerate(stats['top_delays'], 1):
        c.rect(28, y, 764, 33)
        c.text(43, y+21, f'{i}.   {stamp:%d/%m/%Y %H:%M}', 13)
        c.text(775, y+21, f'{delay} min', 14, MEDALS[0], True, True)
        y += 39
    if not stats['top_delays']:
        c.text(38, y+22, 'No delay records for this month.', 13, MUTED)
    c.footer('Archived monthly · recorded history only', 'Quote Observatory')
    return c.finish()


def contact_card(email, linkedin, theme, root):
    c = Card(205, theme, 'CONTACT', 'Let’s connect')
    c.text(28, 93, 'Feel free to reach out.', 23, WHITE, True)
    c.text(28, 122, 'Open to work-study opportunities', 15, MUTED)
    c.text(28, 144, 'and technical projects.', 15, MUTED)
    c.p.append('<path d="M557 61 V154" stroke="#30363d"/>')
    assets = [root/'img/developer/chaty'/f'{theme}.png', root/'img/developer/chaty.png']
    asset = next((p for p in assets if p.is_file()), None)
    if asset:
        uri = base64.b64encode(asset.read_bytes()).decode('ascii')
        c.p.append(f'<image x="625" y="50" width="105" height="84" preserveAspectRatio="xMidYMid meet" xlink:href="data:image/png;base64,{uri}"/>')
        c.text(579, 145, 'I usually answer faster', 12, WHITE)
        c.text(579, 159, 'than my bugs. — Chaty', 12, MUTED)
    c.footer('Choose a contact method below', theme.title()+' Edition')
    return c.finish()


def contact_button(kind, value, theme):
    accent, _, tint, _ = PALETTES[theme]
    title = 'Send an email' if kind=='email' else 'Connect on LinkedIn'
    icon = ('<rect x="20" y="23" width="28" height="21" rx="3"/><path d="M20 24 L34 35 L48 24"/>'
            if kind=='email' else '<rect x="20" y="19" width="28" height="28" rx="5"/><path d="M27 29 V40 M27 25 V25.5 M34 40 V29 M34 33 Q42 25 42 34 V40"/>')
    label = value.removeprefix('https://www.').removeprefix('https://').rstrip('/')
    font_size = min(13, 480//max(1,len(label)))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="400" height="66" viewBox="0 0 400 66" role="img" aria-labelledby="title">
<title id="title">{escape(title)}: {escape(value)}</title>
<rect x="1" y="1" width="398" height="64" rx="11" fill="#0d1117" stroke="{accent}"/>
<rect x="6" y="6" width="388" height="54" rx="8" fill="{tint}" opacity=".35"/>
<g stroke="{accent}" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round">{icon}<path d="M367 37 L378 26 M369 26 H378 V35"/></g>
<g font-family="Arial,sans-serif"><text x="62" y="27" font-size="15" font-weight="700" fill="{WHITE}">{title}</text><text x="62" y="47" font-size="{font_size}" fill="{MUTED}">{escape(label)}</text></g>
</svg>'''


def marker_span(text, start, end):
    if start not in text and end not in text:
        return None
    if text.count(start)!=1 or text.count(end)!=1 or text.index(start)>text.index(end):
        raise ValueError(f'Invalid README markers: {start}')
    return text.index(start), text.index(end)+len(end)


def contact_heading(text):
    m = list(re.finditer(r'(?m)^## 📫 Contact[ \t]*$', text))
    if len(m)!=1:
        raise ValueError('Expected exactly one Contact heading; README unchanged')
    return m[0]


def get_contacts(text):
    h = contact_heading(text)
    section = re.split(r'(?m)^---[ \t]*$|^#{1,2} ', text[h.end():], maxsplit=1)[0]
    existing = marker_span(section, CS, CE)
    if existing:
        s = section[existing[0]:existing[1]]
        em = re.search(r'\[(?:!\[Email\]\(\./img/contact_email\.svg\)|Email)\]\(mailto:([^\s()]+)\)', s)
        li = re.search(r'\[(?:!\[LinkedIn\]\(\./img/contact_linkedin\.svg\)|LinkedIn)\]\((https://(?:www\.)?linkedin\.com/in/[^\s()]+)\)', s)
    else:
        em = re.search(r'(?m)^- .*?Email:\s*([^\s<>]+@[^\s<>]+)\s*$', section)
        li = re.search(r'(?m)^- .*?LinkedIn:\s*(https://(?:www\.)?linkedin\.com/in/[^\s()]+)\s*$', section)
    if not em or not li:
        raise ValueError('Could not read existing Contact links; README unchanged')
    return em[1], li[1]


def archive_keys(root):
    keys = []
    for p in (root/'img/monthly').glob('*.svg'):
        if re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', p.stem):
            keys.append(p.stem)
    return sorted(keys, reverse=True)


def update_readme(text, email, linkedin, keys):
    # Remove old leaderboard only, then place the managed block before Contact.
    for start, end in [(OS, OE), (QS, QE)]:
        span = marker_span(text, start, end)
        if span:
            text = text[:span[0]]+text[span[1]:].lstrip('\n')
    h = contact_heading(text)
    contact = f'{CS}\n![Contact and Mini-Chaty](./img/contact.svg)\n\n[![Email](./img/contact_email.svg)](mailto:{email}) [![LinkedIn](./img/contact_linkedin.svg)]({linkedin})\n{CE}'
    span = marker_span(text, CS, CE)
    if span:
        if span[0]<h.end() or re.search(r'(?m)^## ', text[h.end():span[0]]):
            raise ValueError('Contact markers outside Contact section')
        text = text[:span[0]]+contact+text[span[1]:]
    else:
        # Only migrate the original two adjacent contact lines, never other content.
        pat = r'(?m)^- [^\n]*Email:[^\n]*\n- [^\n]*LinkedIn:[^\n]*'
        tail, n = re.subn(pat, lambda _: contact, text[h.end():], count=1)
        if n!=1:
            raise ValueError('Legacy Contact lines missing')
        text = text[:h.end()]+tail
    h = contact_heading(text)
    block = [QS, '## 💬 Quote Observatory', '', '*One thought a day, a little history along the way.*', '',
             '![All-time quote leaderboard](./img/quote_leaderboard.svg)']
    if keys:
        block += ['', f'[![Latest monthly summary](./img/monthly_latest.svg)](./img/monthly/{keys[0]}.svg)', '',
                  '<details>', '<summary>Monthly report archives</summary>', '']
        for key in keys:
            y,m = map(int,key.split('-'))
            block.append(f'- [{calendar.month_name[m]} {y}](./img/monthly/{key}.svg)')
        block += ['', '</details>']
    else:
        block += ['', '*The first monthly report will appear here once available.*']
    block += ['', '---', QE, '', '']
    signals = marker_span(text, '<!-- PROFILE_SIGNALS_START -->', '<!-- PROFILE_SIGNALS_END -->')
    at = signals[0] if signals and signals[0] < h.start() else h.start()
    text = text[:at]+ '\n'.join(block)+text[at:]
    return text


def run(root=ROOT, today=None, monthly=False, theme=None):
    today = today or datetime.now(ZoneInfo('Europe/Paris')).date()
    readme = root/'README.md'
    text = readme.read_text(encoding='utf-8')
    email, linkedin = get_contacts(text)
    theme = theme or active_theme(text, today)
    entries = read_entries(root/'stats/quotes_history.txt')
    if not entries:
        raise ValueError('No valid quote history; refusing to replace cards')
    delays = read_delays(root/'stats/delay_log.txt')
    if monthly:
        previous = today.replace(day=1)-timedelta(days=1)
        key = previous.strftime('%Y-%m')
        # Recover missed months with actual source data; never invent empty historical reports.
        # Keep the user's existing archive series; don't create pre-launch archives.
        first = min([key]+archive_keys(root))
        months = {d.strftime('%Y-%m') for d, _ in entries + delays if first <= d.strftime('%Y-%m') <= key}
        for month in sorted(months):
            path = root/'img/monthly'/f'{month}.svg'
            if path.exists() and month != key:
                continue
            y,m = map(int, month.split('-'))
            write(path, full_report(stats_for(month, entries, delays), theme_for(date(y,m,calendar.monthrange(y,m)[1]))))
    keys = [k for k in archive_keys(root) if k < today.strftime('%Y-%m')]
    new_text = update_readme(text, email, linkedin, keys)
    write(root/'img/quote_leaderboard.svg', leaderboard(entries, theme))
    write(root/'img/contact.svg', contact_card(email, linkedin, theme, root))
    write(root/'img/contact_email.svg', contact_button('email', email, theme))
    write(root/'img/contact_linkedin.svg', contact_button('linkedin', linkedin, theme))
    if keys:
        write(root/'img/monthly_latest.svg', latest_card(stats_for(keys[0],entries,delays), theme))
    write(readme, new_text)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--monthly', action='store_true')
    args = parser.parse_args()
    run(monthly=args.monthly)
