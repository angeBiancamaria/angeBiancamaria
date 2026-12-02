"""Render the latest complete-month profile report; preserve legacy quote archives."""
from datetime import datetime, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import calendar
from quote_observatory import Card, MUTED, WHITE, write, duration, wrap, QS, QE, marker_span, archive_keys
from seasonal import active_theme, theme_for
from profile_history import read_json, MONTH

ROOT=Path(__file__).resolve().parents[1]
START='<!-- MONTHLY_OBSERVATORY_START -->'
END='<!-- MONTHLY_OBSERVATORY_END -->'


def label(key):
    year,month=map(int,key.split('-'))
    return f'{calendar.month_name[month]} {year}'


def value_or_missing(value):
    return 'N/A' if value is None else str(value)


def items(data):
    year,month=map(int,data['month'].split('-'))
    days=calendar.monthrange(year,month)[1]
    q=data['quotes']; d=data['developer']; c=data['chaty']; f=data['featured_projects']; a=data['workflow_runs']; s=data['seasonal']
    return [('Quote coverage',f"{q['days']}/{days}" if q['published'] else 'N/A'),
            ('Contributions',value_or_missing(d['contributions_on_verified_days'])),
            ('Chaty hourly samples',value_or_missing(c['observed_slots'] or None)),
            ('Completed run samples',value_or_missing(a['sampled_completed_runs'] or None)),
            ('Project hourly samples',value_or_missing(f['observed_slots'] or None)),
            ('Seasonal daily samples',value_or_missing(s['observed_days'] or None))]


def latest(data,theme):
    c=Card(275,theme,'PROFILE MONTHLY REPORT',label(data['month']))
    for i,(name,value) in enumerate(items(data)):
        x=28+(i%3)*258;y=62+(i//3)*83
        c.rect(x,y,248,73)
        c.text(x+12,y+30,value,22,c.accent,True)
        c.text(x+12,y+52,name,12,MUTED)
    c.footer('N/A = unavailable · samples are not views','Full report & archives')
    return c.finish()


def full(data,theme,previous=None):
    d=data['developer'];q=data['quotes']; a=data['workflow_runs']; c=data['chaty']; f=data['featured_projects']; s=data['seasonal'];delay=data['quote_delays']; snapshot=d['latest_snapshot'] or {}
    groups=[('Developer activity', [f"Verified completed days: {d['calendar_days_verified']}",f"Contributions on those days: {value_or_missing(d['contributions_on_verified_days'])}", f"Repository snapshot days: {d['sampled_days']}",f"Latest observed repositories / stars / XP: {value_or_missing(snapshot.get('public_repositories'))} / {value_or_missing(snapshot.get('stars'))} / {value_or_missing(snapshot.get('xp'))}",f"Latest observed current streak: {value_or_missing(snapshot.get('current_streak'))}"]),
    ('Daily quotes',[f"Publications: {q['published']} · recorded days: {q['days']}",f"Worst usable delay: {duration(delay['worst_minutes'])} · negative legacy values excluded: {delay['legacy_negative_excluded']}"]+[f'{n}×  {quote}' for quote,n in list(q['top'].items())[:3]]),
    ('Chaty & Cheapy',[f"Observed hourly slots: {c['observed_slots']} (not visitors)"]+[f'{v}: {n}' for v,n in c['variants'].items()]+[f'{n}×  {quote}' for quote,n in list(c['quotes'].items())[:3]]),
    ('Featured projects',[f"Observed hourly slots: {f['observed_slots']}"]+[f'{repo}: {n}' for repo,n in f['repositories'].items()]),
    ('Automation',[f"Completed attempts sampled: {a['sampled_completed_runs']}",f"Average elapsed time (sample): {value_or_missing(a.get('average_elapsed_seconds'))} s"]+[f'{k}: {v}' for k,v in a['conclusions'].items()]+[name+': '+', '.join(f'{k} {v}' for k,v in counts.items()) for name,counts in a['by_workflow'].items()]),
    ('Seasonal',[f"Observed days: {s['observed_days']}"]+[f'{k}: {v}' for k,v in s['themes'].items()])]
    if previous:
        groups.append(('Previous month comparison (recorded samples only)',[f"Quotes published: {previous['quotes']['published']} → {q['published']}",f"Chaty slots: {previous['chaty']['observed_slots']} → {c['observed_slots']}",f"Featured slots: {previous['featured_projects']['observed_slots']} → {f['observed_slots']}", 'Coverage can differ between months; these are not growth rates.']))
    wrapped=[(name,[line for value in values for line in wrap(value,86)]) for name,values in groups]
    h=105+sum(45+19*len(lines) for _,lines in wrapped)+45
    card=Card(h,theme,'PROFILE MONTHLY REPORT',label(data['month']))
    card.text(28,78,'Recorded observations · zero samples does not mean zero activity',13,MUTED)
    y=98
    for name,lines in wrapped:
        height=35+19*len(lines)
        card.rect(28,y,764,height)
        card.text(42,y+23,name,15,card.accent,True)
        for i,line in enumerate(lines):card.text(42,y+43+i*19,line,13,WHITE)
        y+=height+10
    card.footer('See structured JSON summaries for complete data','Historical coverage varies')
    return card.finish()


def run(root=ROOT, today=None, monthly=False):
    today=today or datetime.now(ZoneInfo('Europe/Paris')).date()
    path=root/'README.md'; text=path.read_text(encoding='utf-8');theme=active_theme(text,today)
    # Only publish completed months, beginning with the existing report series.
    legacy=archive_keys(root)
    keys=sorted(p.stem for p in (root/'stats/summaries').glob('*.json') if MONTH.fullmatch(p.stem) and p.stem<today.strftime('%Y-%m'))
    first=min(legacy) if legacy else (keys[-1] if keys else None)
    if monthly and first:
        for key in keys:
            if key<first:continue
            data=read_json(root/'stats/summaries'/f'{key}.json')
            y,m=map(int,key.split('-')); prev=(date(y,m,1)-timedelta(days=1)).strftime('%Y-%m')
            write(root/'img/profile_monthly'/f'{key}.svg',full(data,theme_for(date(y,m,calendar.monthrange(y,m)[1])),read_json(root/'stats/summaries'/f'{prev}.json') or None))
    archives=sorted((p.stem for p in (root/'img/profile_monthly').glob('*.svg') if MONTH.fullmatch(p.stem) and p.stem in keys),reverse=True)
    if not archives:return
    newest=archives[0];data=read_json(root/'stats/summaries'/f'{newest}.json')
    write(root/'img/profile_monthly_latest.svg',latest(data,theme))
    span=marker_span(text,START,END)
    if span:text=text[:span[0]]+text[span[1]:].lstrip('\n')
    span=marker_span(text,QS,QE)
    if not span:raise ValueError('Quote Observatory markers missing')
    old=text[span[0]:span[1]]
    anchor='![All-time quote leaderboard](./img/quote_leaderboard.svg)'
    if anchor not in old:raise ValueError('Quote leaderboard anchor missing')
    new=old.split(anchor,1)[0]+anchor+'\n\n---\n'+QE
    block=[START,'## 📅 Monthly Observatory','','*A monthly overview of the profile, based on recorded observations.*','',f'[![Latest profile report](./img/profile_monthly_latest.svg)](./img/profile_monthly/{newest}.svg)','','<details>','<summary>Profile report archives</summary>','']
    block += [f'- [{label(k)}](./img/profile_monthly/{k}.svg)' for k in archives]
    block += ['', '</details>','','<details>','<summary>Original quote report archives</summary>','']+[f'- [{label(k)}](./img/monthly/{k}.svg)' for k in legacy]+['','</details>','','---',END,'','']
    write(path,text[:span[0]]+new+'\n\n'+'\n'.join(block)+text[span[1]:].lstrip('\n'))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--monthly',action='store_true');args=p.parse_args();run(monthly=args.monthly)
