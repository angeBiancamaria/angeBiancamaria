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
            (f"Contributions ({d['calendar_days_verified']}/{days} days)",value_or_missing(d['contributions_on_verified_days'])),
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
    """Compact visual report. Unknown data is never displayed as zero activity."""
    d=data['developer'];q=data['quotes'];a=data['workflow_runs'];c=data['chaty'];f=data['featured_projects'];s=data['seasonal'];delay=data['quote_delays'];snapshot=d['latest_snapshot'] or {}
    year,month=map(int,data['month'].split('-')); days=calendar.monthrange(year,month)[1]
    sections=[]
    def metrics(title, values): sections.append(('metrics',title,values))
    def bars(title, values, note=''):
        sections.append(('bars',title,(values,note)))
    def notes(title, lines): sections.append(('notes',title,lines))
    end_streak=value_or_missing(d.get('month_end_streak'))
    if d.get('month_end_streak_lower_bound'):end_streak='≥ '+end_streak
    metrics('Developer activity',[(value_or_missing(d['contributions_on_verified_days']),'Contributions on verified days'),(f"{d['calendar_days_verified']}/{days}",'Calendar days verified'),(end_streak,'Verified month-end streak')])
    daily=d.get('daily_contributions',{})
    if daily: sections.append(('calendar','Daily contributions',daily))
    if snapshot:
        metrics('Latest repository snapshot',[(value_or_missing(snapshot.get('public_repositories')),'Repositories'),(value_or_missing(snapshot.get('stars')),'Stars'),(value_or_missing(snapshot.get('xp')),'XP')])
    metrics('Daily quotes',[(f"{q['days']}/{days}" if q['published'] else 'N/A','Publication days'),(str(len(q['top'])) if q['published'] else 'N/A','Unique quotes'),(duration(delay['worst_minutes']),'Worst recorded delay')])
    bars('Most used quotes',list(q['top'].items())[:3], 'Counts in recorded history · ties are possible')
    bars('Top 5 recorded quote delays',[(r['recorded_local'].replace('T',' '),r['minutes']) for r in delay.get('top_delays',[])], 'Minutes · publication target used at the time')
    bars('Chaty & Cheapy',list(c['variants'].items()),f"{c['observed_slots']} observed hourly slots · not visitor views")
    bars('Chaty quotes',list(c['quotes'].items())[:3])
    bars('Featured projects',list(f['repositories'].items())[:8],f"{f['observed_slots']} observed hourly slots · top 8")
    total=a['sampled_completed_runs']; success=a['conclusions'].get('success',0)
    metrics('Automation health',[(str(total) if total else 'N/A','Completed attempts sampled'),(f'{100*success/total:.1f}%' if total else 'N/A','Observed success rate'),(f"{a['average_elapsed_seconds']} s" if a.get('average_elapsed_seconds') is not None else 'N/A','Average elapsed time')])
    sections.append(('workflows','Workflow outcomes',a['by_workflow']))
    bars('Seasonal themes',list(s['themes'].items()),f"{s['observed_days']} observed days")
    quality=data.get('quality',{}); measured=quality.get('latest')
    if measured:
        t=measured['tests']; coverage=measured['coverage']; lint=measured['ruff']
        metrics('Engineering quality (latest measured commit)',[(f"{t['passed']}/{t['total']}",'Tests passed'),(f"{coverage['percent']:.1f}%",'In-process line coverage'),(value_or_missing(lint['findings']),'Selected Ruff findings')])
        branch=coverage.get('branch',{}).get('percent')
        notes('Quality measurement scope',[f"{quality['measurements']} measured commits · latest {measured['source_sha'][:7]}", 'Branch coverage: '+('N/A' if branch is None else f'{branch:.1f}%'), 'Python profile scripts only; no overall grade.'])

    if previous:
        prior=previous['developer']; py,pm=map(int,previous['month'].split('-')); pd=calendar.monthrange(py,pm)[1]
        comp=[f"Quote publication days: {previous['quotes']['days']}/{pd} → {q['days']}/{days}" if previous['quotes']['published'] and q['published'] else 'Quote comparison unavailable: no recorded publications for one month.']
        if prior['calendar_days_verified']==pd and d['calendar_days_verified']==days:
            comp.append(f"Contributions: {prior['contributions_on_verified_days']} → {d['contributions_on_verified_days']}")
        else: comp.append('Contribution comparison unavailable: incomplete calendar coverage.')
        for name,key in [('Chaty','chaty'),('Featured projects','featured_projects')]:
            v=previous[key]['observed_slots']; w=data[key]['observed_slots']
            comp.append(f'{name} samples: {v if v else "N/A"} → {w if w else "N/A"}')
        comp.append('Sample coverage may differ; sample counts are not growth rates.')
        notes('Previous month comparison',comp)
    def height(kind, payload):
        if kind=='metrics':return 104
        if kind=='calendar':return 132
        if kind=='bars':
            vals,note=payload;return 34+(19 if note else 0)+sum(24+16*len(wrap(str(k),82)) for k,v in vals) if vals else 78+(19 if note else 0)
        if kind=='workflows':return 43+max(1,len(payload))*55
        return 40+19*sum(len(wrap(v,90)) for v in payload)
    h=78+sum(height(kind,payload)+12 for kind,_,payload in sections)+49
    card=Card(h,theme,'PROFILE MONTHLY REPORT',label(data['month']))
    y=65
    for kind,title,payload in sections:
        sh=height(kind,payload);card.rect(28,y,764,sh)
        card.text(42,y+23,title,15,card.accent,True)
        if kind=='metrics':
            for i,(v,l) in enumerate(payload):
                x=42+i*248;card.rect(x,y+36,239,58,'#202b39');card.text(x+10,y+61,v,20,WHITE,True);card.text(x+10,y+80,l,11,MUTED)
        elif kind=='calendar':
            maximum=max(daily.values(),default=1) or 1
            for i in range(days):
                k=f'{data["month"]}-{i+1:02d}'; v=daily.get(k); x=43+i*23.6
                card.rect(x,y+40,19,55,'#263241' if v is not None else '#10161e',2)
                if v is not None:
                    bar=0 if v==0 else max(3,round(55*v/maximum))
                    if bar:card.rect(x,y+95-bar,19,bar,card.accent,2)
                    else:card.rect(x,y+92,19,3,'#566779',2)
                if i%5==0 or i==days-1:card.text(x,y+110,i+1,9,MUTED)
            card.text(42,y+126,'Daily counts · gray tick = verified zero · dark column = unavailable',10,MUTED)
        elif kind=='bars':
            vals,note=payload; yy=y+40
            if note:card.text(42,yy,note,11,MUTED);yy+=19
            if not vals:card.text(42,yy,'No recorded samples (N/A).',13,MUTED)
            maximum=max((v for _,v in vals),default=1) or 1
            for k,v in vals:
                lines=wrap(str(k),82)
                for j,line in enumerate(lines):card.text(42,yy+j*16,line,12,WHITE)
                card.text(778,yy,str(v),12,card.accent,True,True)
                by=yy+len(lines)*16-5;card.rect(42,by,736,5,'#263241',2)
                if v:card.rect(42,by,max(2,round(736*v/maximum)),5,card.accent,2)
                yy+=24+16*len(lines)
        elif kind=='workflows':
            yy=y+43
            if not payload:card.text(42,yy,'No recorded samples (N/A).',13,MUTED)
            for name,counts in sorted(payload.items(),key=lambda item:(-sum(item[1].values()),item[0])):
                n=sum(counts.values());good=counts.get('success',0);bad=counts.get('failure',0);other=n-good-bad
                card.text(42,yy,str(name)[:80],12,WHITE,True)
                card.text(778,yy,f'{n} attempts',12,MUTED,False,True)
                x=42
                for count,color in [(good,'#61c69a'),(bad,'#df8080'),(other,'#d5b36c')]:
                    if count and n:
                        w=736*count/n;card.rect(x,yy+7,w,6,color,0);x+=w
                card.text(42,yy+30,f'{good} success · {bad} failure · {other} other',11,MUTED);yy+=55
        else:
            yy=y+42
            for line in payload:
                for part in wrap(line,90):card.text(42,yy,part,12,MUTED);yy+=19
        y+=sh+12
    card.footer('Recorded observations only · N/A means unavailable','Profile Observatory')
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
