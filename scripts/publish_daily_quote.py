"""Publish one daily quote, then regenerate derived counts from the real history."""
import json, os, random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from quote_observatory import read_entries, write, run as observatory
from daily_quote import run as daily_card

ROOT = Path(__file__).resolve().parents[1]

def append(path, line):
    previous = path.read_text(encoding='utf-8') if path.exists() else ''
    write(path, previous + ('\n' if previous and not previous.endswith('\n') else '') + line + '\n')

def publish(root=ROOT, now=None, scheduled=False, rng=random):
    now = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo('Europe/Paris'))
    history = root/'stats/quotes_history.txt'
    entries = read_entries(history)
    if not any(d.date() == now.date() for d,_ in entries):
        pool = list(dict.fromkeys(json.loads((root/'config/daily_quotes.json').read_text(encoding='utf-8'))))
        if not pool: raise ValueError('Empty quote pool')
        # Reconstruct the current shuffle cycle from recorded history; no new state file.
        used = set()
        for _,q in sorted(entries):
            if q in pool: used.add(q)
            if len(used) == len(pool): used.clear()
        unused = [q for q in pool if q not in used]
        stamp = now.strftime('%Y-%m-%d %H:%M')
        append(history, stamp+' | '+rng.choice(unused))
        if scheduled:
            # Measure lateness relative to today's target, not a guessed missed trigger.
            target = datetime.combine(now.date(), datetime.min.time(), timezone.utc).replace(hour=6, minute=17)
            if now.astimezone(timezone.utc) >= target:
                delay = int((now.astimezone(timezone.utc)-target).total_seconds()//60)
                append(root/'stats/delay_log.txt', f'{stamp} | Delay: {delay} min')
    delay_log = root/'stats/delay_log.txt'
    if not delay_log.exists(): write(delay_log, '')
    entries = read_entries(history)
    rows = sorted(Counter(q for _,q in entries).items(), key=lambda row: (-row[1],row[0].casefold(),row[0]))
    write(root/'stats/quotes_stats.txt', ''.join(f'{q} | {n}\n' for q,n in rows))
    write(root/'stats/top_quotes.txt', ''.join(f'{q} | {n}\n' for q,n in rows[:3]))
    daily_card(root)
    observatory(root, now.date())

if __name__ == '__main__':
    publish(scheduled=os.environ.get('GITHUB_EVENT_NAME') == 'schedule')
