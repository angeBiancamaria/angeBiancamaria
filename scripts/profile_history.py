"""Readable monthly event journals; only explicitly selected public fields are persisted.
Legacy text remains the source for daily quotes until a separate writer migration.
Publication callers stage journals with generated cards in the same Git commit.
"""
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse, hashlib, json, os, re, tempfile
import urllib.request, urllib.parse

ROOT = Path(__file__).resolve().parents[1]
PARIS = ZoneInfo('Europe/Paris')
MODULES = ('daily_quotes','quote_delays','chaty','featured_projects','seasonal','developer','contributions','workflow_runs','quality')
MONTH = re.compile(r'\d{4}-(0[1-9]|1[0-2])\Z')


def atomic(path, value):
    content = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if path.exists() and path.read_text(encoding='utf-8') == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False, suffix='.tmp') as tmp:
        tmp.write(content)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def month_path(root, module, month):
    if module not in MODULES or not MONTH.fullmatch(month):
        raise ValueError('Invalid journal location')
    return root/'stats/history'/module/(month+'.json')


def rows(root, module, month):
    obj = read_json(month_path(root,module,month))
    if not obj:
        return []
    if obj.get('schema') != 1 or obj.get('module') != module or obj.get('month') != month or not isinstance(obj.get('events'),list):
        raise ValueError(f'Invalid history: {module}/{month}')
    return obj['events']


def put(root, module, records):
    """Upsert stable event IDs; retrying the same publication cannot duplicate events."""
    groups = defaultdict(list)
    for event in records:
        groups[event['date'][:7]].append(event)
    for month, incoming in groups.items():
        by_id = {r['id']:r for r in rows(root,module,month)}
        for row in incoming:
            old = by_id.get(row['id'])
            if old and module in ('chaty','featured_projects','seasonal'):
                continue
            if old and module == 'contributions':
                if old.get('complete_day') and not row.get('complete_day'):
                    continue
                # Never let an older cached observation replace newer evidence.
                try:
                    if observed_time(row['verified_at']) < observed_time(old['verified_at']):
                        continue
                except (KeyError, ValueError, TypeError):
                    if old.get('complete_day') and not row.get('complete_day'):
                        continue
                if all(old.get(k)==row.get(k) for k in ('count','complete_day')):
                    continue
            by_id[row['id']] = row
        atomic(month_path(root,module,month), {'schema':1,'module':module,'month':month,'events':sorted(by_id.values(),key=lambda r:(r['date'],r.get('recorded_local') or r.get('observed_at') or r.get('created_at') or '',r['id']))})


def import_legacy(root):
    """Preserve distinct original occurrences (including duplicates); flag negative delay."""
    for filename, module in [('quotes_history.txt','daily_quotes'),('delay_log.txt','quote_delays')]:
        path = root/'stats'/filename
        if not path.exists(): continue
        records=[]; occurrence=Counter(); invalid=0
        for line in path.read_text(encoding='utf-8').splitlines():
            stamp, sep, value=line.partition(' | ')
            try: local=datetime.strptime(stamp.strip(),'%Y-%m-%d %H:%M')
            except ValueError: invalid+=1; continue
            if not sep or not value.strip(): invalid+=1; continue
            digest=hashlib.sha256(line.encode()).hexdigest()[:24]; occurrence[digest]+=1
            row={'id':f'legacy-{digest}-{occurrence[digest]}','date':local.date().isoformat(),'recorded_local':local.isoformat(timespec='minutes'),'timezone':'Europe/Paris','source':filename}
            if module=='daily_quotes': row['quote']=value.strip()
            else:
                match=re.fullmatch(r'Delay:\s*(-?\d+)\s*min',value.strip())
                if not match: invalid+=1;continue
                row['delay_minutes']=int(match[1]);row['usable']=row['delay_minutes']>=0
            records.append(row)
        put(root,module,records)
        if invalid: print(f'{filename}: {invalid} unparsable rows retained in original file')


def observed_time(stamp):
    value=datetime.fromisoformat(stamp.replace('Z','+00:00'))
    if value.tzinfo is None: raise ValueError('Timestamp has no timezone')
    return value.astimezone(PARIS)


def import_calendar(root, now):
    """Recover actual daily counts, including historical days, from verified cache."""
    cache=read_json(root/'stats/developer_cards_cache.json')
    stamp=cache.get('last_fresh_calendar_at')
    if not stamp or not isinstance(cache.get('calendar'),dict): return 0
    try: checked=observed_time(stamp)
    except (ValueError,TypeError): return 0
    if checked>now: return 0
    records=[]
    for day,count in cache['calendar'].items():
        try: d=date.fromisoformat(day)
        except (ValueError,TypeError): continue
        if d.isoformat()!=day or d>checked.date() or type(count) is not int or count<0: continue
        records.append({'id':day,'date':day,'count':count,'verified_at':stamp,
                        'complete_day':d<checked.date(),'source':'github_contribution_calendar'})
    put(root,'contributions',records)
    return len(records)


def collect_developer(root, now, scheduled):
    from developer_cards import streak_stats
    from seasonal import theme_for
    cache=read_json(root/'stats/developer_cards_cache.json')
    meta=read_json(root/'img/developer/data.json')
    stamp=cache.get('last_fresh_calendar_at')
    import_calendar(root,now)
    repo_stamp=cache.get('last_fresh_repos_at')
    if repo_stamp and observed_time(repo_stamp).date()==now.date() and cache.get('repos'):
        # One latest observed repository snapshot per day, with independent calendar freshness.
        repos=cache['repos']; stars=sum(int(r.get('stargazers_count') or 0) for r in repos)
        active=sum((r.get('pushed_at') or '')[:10]>=(now.date()-timedelta(days=30)).isoformat() for r in repos)
        row={'id':now.date().isoformat(),'date':now.date().isoformat(),'verified_at':repo_stamp,'public_repositories':len(repos),'stars':stars,'xp':len(repos)*20+stars*10+active*5}
        if stamp and observed_time(stamp).date()==now.date():
            result=streak_stats(cache['calendar'],now.date())
            if result: row.update(current_streak=result[0],longest_streak_365d=result[1],contributions_365d=result[2],calendar_verified_at=stamp)
        if meta.get('local_date')==now.date().isoformat():
            # Rendered achievements and cached language composition are observations,
            # not assertions that every API field was refreshed today.
            row['cached_language_bytes']=cache.get('languages',{})
            row['rendered_achievements']=meta.get('achievements',[])
        put(root,'developer',[row])
    # Count sampled hourly slots, not views, nor manual or festive previews.
    if scheduled and meta.get('local_date')==now.date().isoformat() and meta.get('theme')==theme_for(now.date()) and meta.get('quote') and meta.get('variant'):
        slot=now.astimezone(timezone.utc).strftime('%Y-%m-%dT%H')
        put(root,'chaty',[{'id':slot,'date':now.date().isoformat(),'observed_at':now.isoformat(timespec='minutes'),'theme':meta['theme'],'variant':meta['variant'],'quote':meta['quote']}])


def collect(root, mode, now=None, scheduled=False, preview=False):
    now=(now or datetime.now(timezone.utc)).astimezone(PARIS)
    if mode in ('quote','monthly'): import_legacy(root)
    if mode=='monthly': print(f'Calendar cache: {import_calendar(root,now)} dated observations available')
    if mode=='developer': collect_developer(root,now,scheduled and not preview)
    if mode=='featured' and scheduled and not preview:
        from seasonal import active_theme, theme_for
        if active_theme((root/'README.md').read_text(encoding='utf-8'),now.date()) != theme_for(now.date()): return
        cache=read_json(root/'stats/featured_project_cache.json')
        slot=now.astimezone(timezone.utc).strftime('%Y-%m-%dT%H')
        if cache.get('name') and cache.get('hour')==slot:
            put(root,'featured_projects',[{'id':slot,'date':now.date().isoformat(),'observed_at':now.isoformat(timespec='minutes'),'repository':cache['name']}])
    if mode=='seasonal' and scheduled and not preview:
        from seasonal import active_theme, theme_for
        theme=active_theme((root/'README.md').read_text(encoding='utf-8'),now.date())
        if theme==theme_for(now.date()):
            put(root,'seasonal',[{'id':now.date().isoformat(),'date':now.date().isoformat(),'theme':theme}])


def workflow_records(root, fetch=None, now=None):
    """Collect completed API runs (not raw payloads). Explicit bounded sample, not all scheduled slots."""
    now=(now or datetime.now(timezone.utc)).astimezone(PARIS)
    owner=os.environ.get('GITHUB_REPOSITORY','angeBiancamaria/angeBiancamaria')
    token=os.environ.get('GH_TOKEN','')
    if fetch is None:
        if not token:return
        def fetch(query):
            req=urllib.request.Request('https://api.github.com/repos/'+owner+'/actions/runs?'+urllib.parse.urlencode(query),headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','User-Agent':'profile-history'})
            with urllib.request.urlopen(req,timeout=12) as res:return json.load(res)
    cutoff=(now.date()-timedelta(days=35)).isoformat()
    records=[]
    try:
        for page in range(1,11):
            result=fetch({'per_page':100,'page':page,'created':'>='+cutoff,'status':'completed'})
            batch=result['workflow_runs']
            if not isinstance(batch,list):raise ValueError('Invalid response')
            for r in batch:
                if not isinstance(r,dict) or r.get('status')!='completed' or not r.get('id') or not r.get('created_at'):continue
                try:
                    local=observed_time(r['created_at'])
                except (ValueError,TypeError,AttributeError):
                    # A malformed record must not prevent later valid runs from being collected.
                    continue
                elapsed=None
                try:
                    seconds=int((observed_time(r['updated_at'])-observed_time(r['run_started_at'])).total_seconds())
                    if 0<=seconds<=86400:elapsed=seconds
                except (KeyError,ValueError,TypeError,AttributeError):pass
                records.append({'id':str(r['id'])+'-'+str(r.get('run_attempt',1)),'date':local.date().isoformat(),'created_at':r['created_at'],'workflow':str(r.get('name') or 'Unknown')[:100],'trigger':str(r.get('event') or 'unknown')[:40],'conclusion':str(r.get('conclusion') or 'unknown')[:40],'elapsed_seconds':elapsed})
            if len(batch)<100:break
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print('Workflow history API incomplete:',type(exc).__name__)
    put(root,'workflow_runs',records)


def histogram(items):return dict(sorted(Counter(items).items(),key=lambda pair:(-pair[1],pair[0])))


def month_end_streak(root, month):
    """Reconstruct consecutive verified active days at month end, not a past snapshot."""
    year, m=map(int,month.split('-'))
    next_month=date(year+1,1,1) if m==12 else date(year,m+1,1)
    cursor=next_month-timedelta(days=1)
    cache={}
    streak=0
    while True:
        key=cursor.strftime('%Y-%m')
        if key not in cache:
            cache[key]={r['date']:r['count'] for r in rows(root,'contributions',key) if r.get('complete_day')}
        count=cache[key].get(cursor.isoformat())
        if count is None:
            return (streak,True) if streak else (None,False)
        if count==0:return streak,False
        streak+=1
        cursor-=timedelta(days=1)


def summary(root, month):
    data={m:rows(root,m,month) for m in MODULES}
    q=data['daily_quotes']; delays=data['quote_delays']; good=[r['delay_minutes'] for r in delays if r['usable']]
    dev=data['developer']; cal=data['contributions']; completed=[r for r in cal if r['complete_day']]; chaty=data['chaty']; featured=data['featured_projects']; season=data['seasonal']; runs=data['workflow_runs']
    end_streak, lower_bound=month_end_streak(root,month)
    quality=data['quality']; latest_quality=max(quality,key=lambda r:r['observed_at'],default=None)
    return {'month':month,'quality':{'measurements':len(quality),'latest':latest_quality},'quotes':{'published':len(q),'days':len({r['date'] for r in q}),'top':histogram(r['quote'] for r in q)},'quote_delays':{'recorded':len(good),'legacy_negative_excluded':len(delays)-len(good),'worst_minutes':max(good,default=None),'average_minutes':round(sum(good)/len(good),1) if good else None,'top_delays':[{'date':r['date'],'recorded_local':r.get('recorded_local',r['date']),'minutes':r['delay_minutes']} for r in sorted((r for r in delays if r['usable']),key=lambda r:(-r['delay_minutes'],r['date']))[:5]]},'chaty':{'observed_slots':len(chaty),'variants':histogram(r['variant'] for r in chaty),'quotes':histogram(r['quote'] for r in chaty)},'featured_projects':{'observed_slots':len(featured),'repositories':histogram(r['repository'] for r in featured)},'seasonal':{'observed_days':len(season),'themes':histogram(r['theme'] for r in season)},'developer':{'sampled_days':len(dev),'month_end_streak':end_streak,'month_end_streak_lower_bound':lower_bound,'latest_snapshot':dev[-1] if dev else None,'calendar_days_verified':len(completed),'daily_contributions':{r['date']:r['count'] for r in completed},'contributions_on_verified_days':sum(r['count'] for r in completed) if completed else None},'workflow_runs':{'sampled_completed_runs':len(runs),'average_elapsed_seconds':round(sum(r['elapsed_seconds'] for r in runs if r['elapsed_seconds'] is not None)/sum(r['elapsed_seconds'] is not None for r in runs),1) if any(r['elapsed_seconds'] is not None for r in runs) else None,'conclusions':histogram(r['conclusion'] for r in runs),'by_workflow':{name:histogram(r['conclusion'] for r in runs if r['workflow']==name) for name in sorted({r['workflow'] for r in runs})}}}


def summaries(root):
    months=sorted({p.stem for module in MODULES for p in (root/'stats/history'/module).glob('*.json') if MONTH.fullmatch(p.stem)})
    result=[]
    for month in months:
        value=summary(root,month);result.append(value);atomic(root/'stats/summaries'/(month+'.json'),{'schema':1,**value})
    # Aggregate only additive observations; never sum streaks, snapshots or rolling contribution totals.
    totals={}
    for module, key in [('quotes','published'),('chaty','observed_slots'),('featured_projects','observed_slots'),('seasonal','observed_days'),('workflow_runs','sampled_completed_runs'),('quality','measurements')]:totals[module]=sum(m[module][key] for m in result)
    distributions={}
    for module,key in [('quotes','top'),('chaty','variants'),('chaty','quotes'),('featured_projects','repositories'),('seasonal','themes'),('workflow_runs','conclusions')]:
        counts=Counter()
        for item in result: counts.update(item[module][key])
        distributions.setdefault(module,{})[key]=dict(sorted(counts.items(),key=lambda x:(-x[1],x[0])))
    atomic(root/'stats/summaries/all_time.json',{'schema':1,'months':months,'recorded_totals':totals,'distributions':distributions})
    return result


def audit(root):
    """Read-only inventory of journals: event counts, duplicate IDs and sizes."""
    result=[]
    for module in MODULES:
        for path in sorted((root/'stats/history'/module).glob('*.json')):
            if not MONTH.fullmatch(path.stem): continue
            events=rows(root,module,path.stem)
            ids=[event['id'] for event in events]
            result.append({'module':module,'month':path.stem,'events':len(ids),
                           'duplicates':len(ids)-len(set(ids)), 'bytes':path.stat().st_size})
    return result


def main(argv=None, root=ROOT):
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('quote','monthly','developer','featured','seasonal','migrate','audit'));args=p.parse_args(argv)
    if args.mode=='audit':
        report=audit(root)
        print(json.dumps({'journals':len(report),'events':sum(r['events'] for r in report),'bytes':sum(r['bytes'] for r in report),'details':report},indent=2))
        return 1 if any(r['duplicates'] for r in report) else 0
    if args.mode=='migrate': import_legacy(root)
    else:
        collect(root,args.mode,scheduled=os.environ.get('GITHUB_EVENT_NAME')=='schedule',preview=os.environ.get('PREVIEW','auto')!='auto')
        if args.mode=='monthly':workflow_records(root)
    summaries(root)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
