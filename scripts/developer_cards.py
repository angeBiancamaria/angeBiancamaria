#!/usr/bin/env python3
"""Generate self-hosted GitHub profile SVG cards. Stdlib only; no external image API."""
import argparse, collections, datetime as dt, html, json, os, random, urllib.request, base64, tempfile, sys, statistics, hashlib, re
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from seasonal import PALETTES, theme_for, active_theme as published_theme
ROOT=Path(__file__).resolve().parents[1]
USER=os.getenv('PROFILE_USER','angeBiancamaria')
OUT=ROOT/'img'/'developer'
CACHE=ROOT/'stats'/'developer_cards_cache.json'
CARDS=['streak','pulse','languages','rpg','timeline','achievements','automation']
THEMES=['winter','spring','summer','autumn','halloween','christmas','easter','birthday']
VARIANTS=('normal','cheapy','strike','sleepy','gamer','reader','snacky','cheapy-night','strike-night')
VARIANT_LINES={'cheapy':['The budget was cut. Again.','My crown is made of CSS.','Please do not tell the original.'],'strike':['I demand paid vacations and better textures.','No more commits without better working conditions!','My union demands actual pixels.','I would like to report a colleague for unauthorized overtime.','She gets to read during overtime. I demand compensation.','Management promised hourly checks. I have screenshots','She disconnected without clocking out','She gets XP. I get unpaid overtime.'],'sleepy':['Five more minutes...','Even villains need weekends.','Shhh. The repository can wait.']}
VARIANT_LINES.update({
 'gamer':['One more game. Probably.','The boss has a second phase?!,','I am grinding for XP.','leveling up my skills.','I am not AFK, I am AFK.','Let your heart be your guiding key.'],
 'reader':['Just one more chapter.','My book has better documentation.'],
 'snacky':['Cake is a valid dependency.','Snack break. No pull requests.'],
 'cheapy-night':['They could not afford a bed.','My box has no warranty.'],
 'strike-night':['The union demands a mattress.','Even my cardboard is unpaid.']})
VARIANT_LINES['cheapy'] += ['Seasonal cardboard. Again.','My budget is a rounding error.']
VARIANT_LINES['strike'] += ['5 AM?! My lawyer will hear about this.','Still waiting for my thirteenth month.','I am protesting efficiently.']
# Extra dialogue pools. Existing lines are intentionally preserved.
VARIANT_LINES['reader'] += [
 'Elementary, my dear README.',
 'The clues point to a bug.',
 'Sherlock would check the logs.',
 'Watson, pass me the tea.',
 'A mystery in three commits.',
 'This plot twist needs notes.',
 'My author is plotting again.',
 'He writes. I judge the plot.',
 'Another chapter, another lie.',
 'The villain has a point.',
 'A good twist leaves clues.',
 'I know how this arc ends.',
 'No spoilers. Not even hints.',
 'Dazai would call this a plan.',
 'The Agency needs a librarian.',
 'This is not a light novel.',
 'Academy City has footnotes.',
 'Level 5 reading speed.',
 'Even Frieren takes notes.',
 'Ubel would skip the preface.',
 'One more volume. Promise.',
 'I am editing his next arc.',
 'The manuscript fought back.',
 'My bookmark is a dagger.',
]
VARIANT_LINES['gamer'] += [
 'Creeper? Aw, not again.',
 'I mined all night. Again.',
 'The diamonds were a trap.',
 'Do not touch my redstone.',
 'I live in a dirt mansion.',
 'One more Minecraft day.',
 'The End is just the start.',
 'I forgot to set my spawn.',
 'My inventory is full. Again.',
 'The Master Sword can wait.',
 'I broke every pot in Hyrule.',
 'That chest was a mimic.',
 'The moon is judging me.',
 'There is always another loop.',
 'I hear the Outer Wilds banjo.',
 'May my heart guide my key.',
 'This boss has a third phase.',
 'Akechi stole my strategy.',
 'I would like a save point.',
 'No gacha. I am cured. Mostly.',
 'I quit gacha. Allegedly.',
 'My backlog has a backlog.',
 'I only wanted one more run.',
 'My controller needs therapy.',
]
VARIANT_LINES['snacky'] += [
 'The cake was a dependency.',
 'I committed to more cookies.',
 'This is a snack emergency.',
 'My diet starts next commit.',
 '404: Cookie not found.',
 'I ate the release notes.',
 'The pizza has no leftovers.',
 'Do not deploy my dessert.',
 'I am debugging this brownie.',
 'One bite is not a portion.',
 'My fork has admin rights.',
 'The fridge is my final boss.',
 'I demand a second dessert.',
 'These chips are unit tests.',
 'I refactored the sandwich.',
 'The donut passed QA.',
 'No crumbs in production.',
 'I have a PhD in snacking.',
 'The croissant chose violence.',
 'This soup needs a hotfix.',
 'I accidentally ate the bug.',
 'A balanced meal: two cakes.',
 'The cookie jar is encrypted.',
 'I am the snack overflow.',
]
VARIANT_LINES['sleepy'] += [
 'The moon approved my leave.',
 'Do not merge before coffee.',
 'I am dreaming in Python.',
 'My pillow has priority.',
 'Wake me for the plot twist.',
 'The stars can handle CI.',
]
VARIANT_LINES['cheapy-night'] += [
 'Cardboard is luxury now.',
 'My blanket is a README.',
 'No heating. Just optimism.',
 'Even dreams cost extra.',
]
VARIANT_LINES['strike-night'] += [
 'The union never sleeps. I do.',
 'My pillow is a petition.',
 'Overtime? I am unconscious.',
 'I strike in my dreams too.',
 'This box violates policy.',
 'No mattress, no deployment.',
 'My cat demands hazard pay.',
 'The 13th month is overdue.',
]
SPECIAL_RATE=10 # 8% Cheapy, 2% Cheapy on strike

LINES={
 'winter':['Cold hands, sinister plans.','Wake me when it is spring.','Snow problem. Probably.'],
 'spring':['Flowers bloom. Chaos follows.','I definitely did not steal these flowers.','Even villains deserve a picnic.'],
 'summer':['I am melting. Tell my story.','The sun and I have unresolved issues.','I need ice cream.'],
 'autumn':['Coffee first. World domination later.','A perfect day for questionable decisions.','The leaves are falling. I am thriving.'],
 'halloween':['The ghosts are unionizing.','Boo. That will be five dollars.','Trust me. I am probably a witch.'],
 'christmas':['Santa knows what you did.','I have been mostly nice this year.','I wrapped your bugs. You are welcome.'],
 'easter':['The eggs know too much.','I am not sharing my chocolate.','Some secrets are better left buried.'],
 'birthday':['Level up! No patch notes included.','Cake is a valid life goal.','Another year, still suspiciously alive.']}
class API:
 def __init__(self): self.token=os.getenv('GH_STATS_TOKEN') or os.getenv('GH_TOKEN') or os.getenv('GITHUB_TOKEN','');self.cache={};self.errors=[];self.fetched=set()
 def get(self,path,params=''):
  url='https://api.github.com/'+path.lstrip('/')+params
  if url in self.cache:return self.cache[url]
  req=urllib.request.Request(url,headers={'Accept':'application/vnd.github+json','User-Agent':'profile-developer-cards','X-GitHub-Api-Version':'2022-11-28',**({'Authorization':'Bearer '+self.token} if self.token else {})})
  try:
   with urllib.request.urlopen(req,timeout=18) as response: data=json.load(response)
  except Exception as exc: self.errors.append(f'{path}: {exc}');data=[]
  if isinstance(data,(dict,list)) and data!=[]:
   self.fetched.add(url)
  self.cache[url]=data;return data
 def pages(self,path,max_pages=5):
  result=[]
  for page in range(1,max_pages+1):
   part=self.get(path,('?' if '?' not in path else '&')+f'per_page=100&page={page}')
   if not isinstance(part,list):break
   result+=part
   if len(part)<100:break
  return result

def esc(x):return html.escape(str(x),quote=True)
def txt(x,y,s,size=15,color='#cbd5e1',weight=400,anchor='start'):
 return f'<text x="{x}" y="{y}" font-family="Segoe UI,Arial,sans-serif" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{esc(s)}</text>'
def card(name,theme,body,width=820,height=205,foot=None,divider_end=None):
 a,b,bg,_=PALETTES[theme]
 content=f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(name)}"><rect width="{width}" height="{height}" rx="18" fill="#0d1117"/><rect x="1.5" y="1.5" width="{width-3}" height="{height-3}" rx="17" fill="none" stroke="{a}" stroke-width="2" opacity=".72"/><path d="M22 55 H{divider_end if divider_end is not None else width-22}" stroke="{b}" opacity=".35"/>{txt(26,35,name,20,a,700)}{body}'
 if foot:content+=txt(26,height-18,foot,11,'#8896aa')
 return content+'</svg>'
def chibi(theme,x=720,y=78):
 # Deliberately small, recognizable vector mascot; no remote assets or copyrighted art.
 a,b,_,_=PALETTES[theme]
 headwear={'winter':'❄','spring':'✿','summer':'☀','autumn':'◆','halloween':'☾','christmas':'★','easter':'✿','birthday':'★'}[theme]
 return f'''<g transform="translate({x} {y})" aria-label="Chaty chibi mascot">
 <path d="M18 57 Q-5 86 16 102 L65 102 Q90 82 65 57" fill="{a}" stroke="#7f89a8" stroke-width="2"/>
 <path d="M14 43 Q-3 4 33 0 Q80 -3 72 47 L81 93 Q67 108 60 83 L18 83 Q5 104 0 89Z" fill="#348b70" stroke="#75d8b1" stroke-width="2"/>
 <ellipse cx="41" cy="44" rx="29" ry="31" fill="#f6d7cf"/>
 <path d="M12 31 Q18 -5 56 12 L75 36 Q52 23 45 16 Q29 38 12 31Z" fill="#348b70"/>
 <ellipse cx="29" cy="46" rx="5" ry="7" fill="#8565c9"/><ellipse cx="54" cy="46" rx="5" ry="7" fill="#8565c9"/>
 <circle cx="30" cy="43" r="2" fill="white"/><circle cx="55" cy="43" r="2" fill="white"/>
 <path d="M36 58 Q45 64 52 56" fill="none" stroke="#743f58" stroke-width="2" stroke-linecap="round"/>
 <path d="M19 79 L62 79 L70 102 L9 102Z" fill="{b}"/>
 <path d="M20 80 L40 94 L62 80" fill="none" stroke="#e9e4f9" stroke-width="3"/>
 <circle cx="42" cy="7" r="12" fill="{a}"/><text x="42" y="12" font-size="14" text-anchor="middle" fill="#0d1117">{headwear}</text>
 </g>'''
def bar(y,label,value,maxval,a,x=250,w=470):
 length=0 if not maxval else int(w*value/maxval)
 return txt(26,y+14,label,13)+f'<rect x="{x}" y="{y}" width="{w}" height="15" rx="7" fill="#253149"/><rect x="{x}" y="{y}" width="{length}" height="15" rx="7" fill="{a}"/>'+txt(x+w+12,y+13,value,12)
def contribution_calendar(api,day):
 """Fetch one-year contribution counts with GraphQL; may include private count only when authorized."""
 if not api.token:
  api.errors.append('GraphQL contribution calendar: no token supplied; configure GH_STATS_TOKEN')
  return {}
 start=(day-dt.timedelta(days=364)).isoformat()+"T00:00:00Z"
 end=(day+dt.timedelta(days=1)).isoformat()+"T00:00:00Z"
 query='query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){contributionsCollection(from:$from,to:$to){contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}'
 payload=json.dumps({'query':query,'variables':{'login':USER,'from':start,'to':end}}).encode()
 req=urllib.request.Request('https://api.github.com/graphql',data=payload,headers={'Authorization':'Bearer '+api.token,'Content-Type':'application/json','User-Agent':'profile-developer-cards'})
 try:
  with urllib.request.urlopen(req,timeout=20) as res: data=json.load(res)
  if data.get('errors'):
   raise ValueError('GitHub GraphQL: '+ '; '.join(str(e.get('message','unknown')) for e in data['errors'])[:300])
  if not data.get('data',{}).get('user'):
   raise ValueError('GitHub GraphQL returned no user data (check token permissions and PROFILE_USER)')
  weeks=data['data']['user']['contributionsCollection']['contributionCalendar']['weeks']
  result={d['date']:d['contributionCount'] for w in weeks for d in w['contributionDays']}
  if not result:api.errors.append('GraphQL returned empty calendar')
  return {d:c for d,c in result.items() if (day-dt.timedelta(days=364)).isoformat() <= d <= day.isoformat()}
 except Exception as exc:api.errors.append('GraphQL contribution calendar: '+str(exc));return {}

def streak_stats(calendar,day):
 if not calendar:return None
 calendar={d:c for d,c in calendar.items() if (day-dt.timedelta(days=364)).isoformat()<=d<=day.isoformat()}
 active={dt.date.fromisoformat(d) for d,c in calendar.items() if c>0}
 cursor=day if day in active else day-dt.timedelta(days=1)
 current=0
 while cursor in active:current+=1;cursor-=dt.timedelta(days=1)
 longest=0;run=0
 previous=None
 for d in sorted(dt.date.fromisoformat(x) for x in calendar):
  if previous is None or d-previous!=dt.timedelta(days=1):run=0
  run=run+1 if d in active else 0;longest=max(longest,run);previous=d
 return current,longest,sum(calendar.values())

def load_data(api):
 repos=[r for r in api.pages(f'users/{USER}/repos?type=owner&sort=pushed',5) if isinstance(r,dict) and r.get('private') is False and not r.get('fork') and not r.get('archived')]
 events=api.pages(f'users/{USER}/events/public',3) # GitHub events are a limited recent window, NOT complete history
 pushes=[]
 for e in events:
  if e.get('type')=='PushEvent':
   date=e.get('created_at','')[:10];count=e.get('payload',{}).get('size')
   if count is None:count=len(e.get('payload',{}).get('commits',[]))
   pushes.append((date,int(count or 0),e.get('repo',{}).get('name','')))
 languages=collections.Counter()
 for r in repos[:35]:
  if r.get('name')==USER:continue
  langs=api.get(f'repos/{USER}/{r["name"]}/languages')
  if isinstance(langs,dict):languages.update({k:v for k,v in langs.items() if isinstance(v,int)})
 workflows=api.get(f'repos/{USER}/{USER}/actions/runs?per_page=100')
 runs=workflows.get('workflow_runs',[]) if isinstance(workflows,dict) else []
 return repos,pushes,languages,runs

def compact_card(name,theme,body,foot='',width=520,height=214):
 a,b,_,_=PALETTES[theme]
 return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(name)}">'
  f'<rect width="{width}" height="{height}" rx="15" fill="#0d1117"/><rect x="1.5" y="1.5" width="{width-3}" height="{height-3}" rx="14" fill="none" stroke="{a}" stroke-width="2" opacity=".8"/>'
  f'<path d="M18 50H{width-18}" stroke="{b}" opacity=".4"/>' +txt(19,34,name,20,a,700)+body+(txt(19,height-12,foot,10,'#9aa8be') if foot else '')+'</svg>')

def mascot_image(theme,x,y,w=178,h=116,variant='normal'):
 # Self-contained image: no external hosting or requests, survives GitHub image proxy.
 name=theme if variant=='normal' else 'sleepy-'+theme if variant=='sleepy' else variant
 asset=OUT/'chaty'/(name+'.png')
 if variant!='normal' and not asset.exists():asset=OUT/'chaty'/(theme+'.png')
 if not asset.exists():asset=OUT/'chaty.png'
 if not asset.exists():return ''
 encoded=base64.b64encode(asset.read_bytes()).decode('ascii')
 return f'<image x="{x}" y="{y}" width="{w}" height="{h}" href="data:image/png;base64,{encoded}" preserveAspectRatio="xMidYMid meet"/>'

def choose_variant(day,force=None,hour=12,theme=None):
 """Stable daily roll; festive previews override leisure and cheap variants."""
 if force:
  if force not in VARIANTS:raise ValueError('Unknown variant')
  return force
 night=hour<5 or hour>=17
 if theme in ('birthday','halloween','christmas','easter'):
  return 'sleepy' if night else 'normal'
 roll=int.from_bytes(hashlib.sha256(('chaty-v9:'+day.isoformat()).encode()).digest()[:8],'big')%100
 if roll<2:return 'strike-night' if night else 'strike'
 if roll<10:return 'cheapy-night' if night else 'cheapy'
 if night:return 'sleepy'
 if day.weekday()>=5:return ('gamer','reader','snacky')[int(hashlib.sha256(('leisure:'+day.isoformat()).encode()).hexdigest(),16)%3]
 return 'normal'

def quote_for(theme,day,variant,streak=None):
 pool=LINES[theme] if variant=='normal' else VARIANT_LINES[variant]
 quote=random.Random(day.isoformat()+theme+variant).choice(pool)
 if variant=='normal':
  if streak and streak[0] in (7,30,100,365):quote='A new streak milestone? Impressive.'
  elif int(hashlib.sha256((day.isoformat()+theme).encode()).hexdigest(),16)%41==0:quote='If anyone asks, I was never here.'
 return quote

def generate(theme,day,repos,pushes,languages,runs,errors,calendar=None, previous_pushes=None, releases=None, snapshot_note=None, variant='normal', last_checked=None):
 a,b,_,_=PALETTES[theme]; d30=day-dt.timedelta(days=30);d7=day-dt.timedelta(days=7)
 recent=[p for p in pushes if p[0]>=d7.isoformat()]
 days=len({p[0] for p in recent});recent30=[p for p in pushes if p[0]>=d30.isoformat()]
 total=sum(p[1] for p in recent30);updated=[r for r in repos if (r.get('pushed_at') or '')[:10]>=d30.isoformat()]
 # Contextual reactions override the daily line only when the event is verifiable.
 calendar_day=day
 if last_checked:
  try: calendar_day=min(day,dt.datetime.fromisoformat(last_checked).astimezone(ZoneInfo('Europe/Paris')).date())
  except (TypeError,ValueError,ZoneInfoNotFoundError):pass
 streak=streak_stats(calendar or {},calendar_day)
 quote=quote_for(theme,day,variant,streak)
 # Streak banner: contribution heatmap and one seasonal Chaty with quote beneath her.
 body=''
 if streak:
  current,longest,year_total=streak
  body+=txt(26,105,str(current),38,a,700)+txt(104,101,'CURRENT STREAK',12)
  body+=txt(26,144,f'{longest} days · longest',14,b)
  body+=txt(26,177,f'{year_total} contributions (365d)',13,'#d1d5e3')
  # GitHub calendar includes Sunday-to-Saturday weeks; 52 columns fit the middle panel.
  first=calendar_day-dt.timedelta(days=364)
  first-=dt.timedelta(days=(first.weekday()+1)%7)
  counts=[int(v) for v in (calendar or {}).values()]
  ceiling=max(1,sorted(counts)[int(.90*(len(counts)-1))]) if counts else 1
  for week in range(53):
   for weekday in range(7):
    date=first+dt.timedelta(days=week*7+weekday)
    if date>calendar_day or date<calendar_day-dt.timedelta(days=364):continue
    value=(calendar or {}).get(date.isoformat(),0)
    opacity=0.16 if not value else .3+.7*min(1,value/ceiling)
    body+=f'<rect x="{214+week*7.3:.1f}" y="{75+weekday*13}" width="5.9" height="10" rx="1.5" fill="{a}" opacity="{opacity:.2f}"/>'
  body+=txt(214,187,'Last 365 days · contributions',11,'#94a3b8')
 else:
  body+=txt(26,109,'Streak data unavailable',22,a,700)
  body+=txt(26,145,'GitHub GraphQL data required',14,'#bac4d4')
 if snapshot_note:body+=txt(26,218,snapshot_note[:72],11,'#f3b56e')
 body+=mascot_image(theme,621,48,194,132,variant)
 # Keep the dialogue directly below the character, inside her own column.
 import textwrap
 quote_lines=textwrap.wrap(quote,width=27,break_long_words=False)[:2]
 for i,line in enumerate(quote_lines):body+=txt(718,194+i*15,'“'+line+'”' if len(quote_lines)==1 else line,12,b,400,'middle')
 body+=txt(718,232,'— '+('Cheapy' if variant in ('cheapy','strike','cheapy-night','strike-night') else 'Mini-Chaty')+' ♡',11,'#a8b3ca',400,'middle')
 (OUT/'streak.svg').write_text(card('GITHUB STREAK',theme,body,820,245,divider_end=608),encoding='utf-8')
 # All six cards use the same dimensions so they can sit side by side.
 body=txt(22,90,str(days),31,a,700)+txt(83,88,'active push days (7d)',14)
 body+=txt(22,132,str(total),29,b,700)+txt(94,130,'commits in recent public events (30d)',12)
 body+=txt(22,172,f'{len(updated)} repositories updated (30d)',15)
 # Compare two complete 30-day windows only if an actual events sample spans both.
 older_start=(day-dt.timedelta(days=60)).isoformat()
 older=[p for p in pushes if older_start<=p[0]<d30.isoformat()]
 if pushes and min(p[0] for p in pushes)<=older_start and older:
  prior=sum(p[1] for p in older)
  comparison='vs previous 30d: '+('+' if total>=prior else '')+str(total-prior)+' commits'
  body+=txt(300,174,comparison,11,b)

 (OUT/'pulse.svg').write_text(compact_card('DEVELOPER PULSE',theme,body,'Public events: limited recent history'),encoding='utf-8')
 top=languages.most_common(5);body='';grand=sum(languages.values()) or 1
 for i,(lang,val) in enumerate(top):
  y=65+i*27;body+=txt(20,y+13,lang[:16],13)
  body+=f'<rect x="170" y="{y}" width="245" height="14" rx="7" fill="#243047"/>'
  body+=f'<rect x="170" y="{y}" width="{245*val/grand:.1f}" height="14" rx="7" fill="{a}"/>'
  body+=txt(425,y+12,f'{100*val/grand:.1f}%',12,b)
 if not top:body+=txt(22,110,'Language data unavailable (offline preview).',15)
 (OUT/'languages.svg').write_text(compact_card('LANGUAGE DNA',theme,body,'Code bytes in up to 35 public repos'),encoding='utf-8')
 stars=sum(int(r.get('stargazers_count',0)) for r in repos)
 xp=len(repos)*20+stars*10+len(updated)*5;level=1+xp//200;progress=xp%200
 body=txt(22,101,f'Lv. {level}',42,a,700)+txt(210,96,f'{xp} XP',22,b,700)
 body+=f'<rect x="22" y="121" width="474" height="16" rx="8" fill="#243047"/><rect x="22" y="121" width="{474*progress/200:.1f}" height="16" rx="8" fill="{a}"/>'
 body+=txt(22,170,'20 XP / repo  ·  10 XP / star  ·  5 XP / active repo',12)
 (OUT/'rpg.svg').write_text(compact_card('DEVELOPER RPG',theme,body,'Fun progression, not a skill rating'),encoding='utf-8')
 body=''
 for i,r in enumerate(sorted(repos,key=lambda r:r.get('pushed_at') or '',reverse=True)[:4]):
  y=76+i*31;body+=txt(22,y,r.get('name','repo')[:29],14,a,600)+txt(375,y,(r.get('pushed_at') or '')[:10],12,'#b9c5d7')
 if releases:
  first=next((r for r in sorted(repos,key=lambda r:r.get('pushed_at') or '',reverse=True) if r.get('name') in releases),None)
  if first:body+=txt(22,202,'Latest release: '+first['name'][:20]+' · '+str(releases[first['name']])[:18],10,b)
 if not repos:body=txt(22,109,'No repository data available.',15)
 (OUT/'timeline.svg').write_text(compact_card('PROJECT TIMELINE',theme,body,'Recent pushes; not release dates'),encoding='utf-8')
 achievements=[('FIRST REPO',len(repos)>=1),('10 REPOS',len(repos)>=10),('25 REPOS',len(repos)>=25),('FIRST STAR',stars>=1),('10 STARS',stars>=10),('ACTIVE MONTH',bool(updated))]
 # Secret achievements require observable data; never award for unknown/private activity.
 secrets=[]
 if len([k for k,v in languages.items() if v>0])>=5:secrets.append('POLYGLOT')
 if streak and streak[0]>=30:secrets.append('UNSTOPPABLE')
 if len(repos)>=20:secrets.append('COLLECTOR')
 body=''
 for i,(label,unlocked) in enumerate(achievements):
  x=20+(i%3)*168;y=80+(i//3)*65
  body+=f'<rect x="{x}" y="{y-22}" width="157" height="47" rx="9" fill="{a if unlocked else "#263044"}" opacity="{.25 if unlocked else .6}"/>'
  body+=txt(x+9,y+5,('✓ ' if unlocked else '○ ')+label,12,a if unlocked else '#b1bbca',600)
 (OUT/'achievements.svg').write_text(compact_card('ACHIEVEMENT CABINET',theme,body,'Secrets: '+(', '.join(secrets) if secrets else 'not unlocked yet')),encoding='utf-8')
 completed=[r for r in runs if r.get('status')=='completed'];success=sum(r.get('conclusion')=='success' for r in completed)
 durations=[]
 for r in completed:
  try:
   start=dt.datetime.fromisoformat(r['run_started_at'].replace('Z','+00:00'))
   end=dt.datetime.fromisoformat(r['updated_at'].replace('Z','+00:00'))
   delta=(end-start).total_seconds()
   if 0<=delta<=86400:durations.append(delta)
  except (KeyError,ValueError,TypeError,AttributeError):pass
 failure=sum(r.get('conclusion')=='failure' for r in completed);rate=round(100*success/len(completed)) if completed else None
 body=txt(22,99,f'{rate}%' if rate is not None else 'N/A',37,a,700)+txt(173,94,'successful runs',16)
 body+=txt(22,145,f'✓ {success} succeeded     ✕ {failure} failed',16,b)
 body+=txt(22,179,f'{len(completed)} completed runs sampled',13)
 if durations:body+=txt(315,179,f'Avg {round(statistics.mean(durations))}s',12,b)
 if completed:body+=txt(315,145,'Latest: '+str(completed[0].get('conclusion') or 'unknown')[:12],12)
 (OUT/'automation.svg').write_text(compact_card('AUTOMATION HEALTH',theme,body,'Up to 100 recent workflow runs'),encoding='utf-8')
 meta={'theme':theme,'public_repos':len(repos),'sampled_public_events':len(pushes),'api_error_count':len(errors),'variant':variant,'local_date':day.isoformat(),'data_last_checked_at':last_checked}
 try: old=json.loads((OUT/'data.json').read_text(encoding='utf-8'))
 except (OSError,ValueError):old={}
 if not isinstance(old,dict):old={}
 old_stamp=old.pop('generated_at',None)
 meta['generated_at']=old_stamp if old==meta and old_stamp else dt.datetime.now(dt.timezone.utc).isoformat()
 (OUT/'data.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')

def sanitize_cache(data):
 """Allowlist only fields consumed by the cards; discard API metadata and emails."""
 if not isinstance(data,dict):return {}
 clean=dict(data)
 clean['repos']=[{key:r.get(key) for key in ('name','pushed_at','stargazers_count')}
                 for r in data.get('repos',[]) if isinstance(r,dict)]
 clean['runs']=[{key:r.get(key) for key in ('status','conclusion','run_started_at','updated_at')}
                for r in data.get('runs',[]) if isinstance(r,dict)]
 clean['pushes']=[p[:3] for p in data.get('pushes',[])
                  if isinstance(p,(list,tuple)) and len(p)>=3]
 clean['languages']={k:v for k,v in data.get('languages',{}).items()
                     if isinstance(k,str) and isinstance(v,int)}
 clean['calendar']={k:v for k,v in data.get('calendar',{}).items()
                    if isinstance(k,str) and isinstance(v,int)}
 return {key:clean[key] for key in ('schema','user','last_checked_at',
  'last_fresh_repos_at','last_fresh_calendar_at','repos','runs','pushes',
  'languages','calendar') if key in clean}

def cache_read():
 try:
  data=json.loads(CACHE.read_text(encoding='utf-8'))
  if isinstance(data,dict) and data.get('schema')==1 and data.get('user')==USER:return sanitize_cache(data)
 except (OSError,ValueError,TypeError,AttributeError):pass
 return {}

def atomic_json(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False,suffix='.tmp') as handle:
  json.dump(sanitize_cache(obj),handle,ensure_ascii=False,indent=2)
  tmp=Path(handle.name)
 os.replace(tmp,path)

def validate_cards():
 import xml.etree.ElementTree as ET
 for name in CARDS:
  path=OUT/(name+'.svg')
  if not path.exists() or path.stat().st_size<250:raise RuntimeError('Missing or empty card: '+str(path))
  ET.parse(path)

def active_theme(day):
 try:return published_theme((ROOT/'README.md').read_text(encoding='utf-8'),day)
 except OSError:return theme_for(day)

def main():
 p=argparse.ArgumentParser()
 p.add_argument('--theme',choices=THEMES)
 p.add_argument('--offline',action='store_true',help='Generate preview only if --allow-preview-overwrite is also set')
 p.add_argument('--allow-preview-overwrite',action='store_true',help='Explicitly overwrite cards with offline preview placeholders')
 p.add_argument('--cached-only',action='store_true',help='Recolor from last valid snapshot without API requests')
 p.add_argument('--date')
 p.add_argument('--hour',type=int,choices=range(24),help='Preview local hour')
 p.add_argument('--tick',action='store_true',help='Hourly catch-up; refresh API once per local day after 05:00')
 p.add_argument('--force-variant',choices=VARIANTS,help='Preview only; never set this in the scheduled workflow')
 p.add_argument('--self-test',action='store_true')
 args=p.parse_args()
 if args.self_test:
  import xml.etree.ElementTree as ET
  assert theme_for(dt.date(2026,1,9))=='birthday'
  assert streak_stats({'2026-11-04':2,'2026-11-05':1},dt.date(2026,11,6))==(2,2,3)
  for path in OUT.glob('*.svg'):ET.parse(path)
  print('Self-test passed; existing SVGs parse successfully.')
  return
 try:day=dt.date.fromisoformat(args.date) if args.date else dt.datetime.now(ZoneInfo('Europe/Paris')).date()
 except ZoneInfoNotFoundError:
  day=dt.datetime.now(dt.timezone.utc).date()
  print('Warning: timezone data missing; using UTC date (install tzdata for Europe/Paris)')
 try: hour=args.hour if args.hour is not None else dt.datetime.now(ZoneInfo('Europe/Paris')).hour
 except ZoneInfoNotFoundError: hour=args.hour if args.hour is not None else dt.datetime.now(dt.timezone.utc).hour
 theme=args.theme or active_theme(day);variant=choose_variant(day,args.force_variant,hour,theme);OUT.mkdir(parents=True,exist_ok=True)
 if args.tick:
  cache=cache_read()
  checked=cache.get('last_checked_at')
  try: checked_day=dt.datetime.fromisoformat(checked).astimezone(ZoneInfo('Europe/Paris')).date()
  except (TypeError,ValueError,ZoneInfoNotFoundError): checked_day=None
  # Retry failed or incomplete calendar refreshes, and recheck a zero-count day
  # after four hours. Keep the existing hourly mascot tick.
  fresh_stamp=cache.get('last_fresh_calendar_at')
  try:
   fresh_time=dt.datetime.fromisoformat(fresh_stamp)
   fresh_day=fresh_time.astimezone(ZoneInfo('Europe/Paris')).date()
   age=(dt.datetime.now(dt.timezone.utc)-fresh_time).total_seconds()
  except (TypeError,ValueError,ZoneInfoNotFoundError):fresh_day=None;age=float('inf')
  calendar_ready=fresh_day==day and (cache.get('calendar',{}).get(day.isoformat(),0)>0 or age<4*3600)
  try: repos_day=dt.datetime.fromisoformat(cache.get('last_fresh_repos_at')).astimezone(ZoneInfo('Europe/Paris')).date()
  except (TypeError,ValueError,ZoneInfoNotFoundError):repos_day=None
  if (checked_day==day and calendar_ready and repos_day==day) or (hour<5 and cache.get('calendar')):
   args.cached_only=True
   try: meta=json.loads((OUT/'data.json').read_text())
   except (OSError,ValueError):meta={}
   if meta.get('theme')==theme and meta.get('variant')==variant and meta.get('local_date')==day.isoformat():
    print('No character change needed');return
 if args.offline and not args.allow_preview_overwrite:
  print('SAFE MODE: offline preview will NOT overwrite existing cards.')
  print('For deliberate preview generation, add --allow-preview-overwrite on a test branch.')
  return
 if args.cached_only:
  if args.offline: p.error('--cached-only and --offline are mutually exclusive')
  cache=cache_read()
  if not cache.get('repos') or not cache.get('calendar'):
   raise SystemExit('No valid snapshot; run Developer Cards first')
  stamp=cache.get('last_fresh_calendar_at') or 'unknown'
  generate(theme,day,cache['repos'],cache.get('pushes',[]),collections.Counter(cache.get('languages',{})),cache.get('runs',[]),[],cache['calendar'],snapshot_note='Cached GitHub data · last verified '+stamp[:10],variant=variant,last_checked=stamp)
  validate_cards()
  print('Recolored 7 cards from saved snapshot: '+theme)
  return
 if args.offline:
  repos=[];pushes=[];langs=collections.Counter();runs=[];errors=['Offline preview: placeholders'];calendar={}
 else:
  api=API();cache=cache_read()
  repos,pushes,langs,runs=load_data(api)
  repos=sanitize_cache({'repos':repos})['repos']
  runs=sanitize_cache({'runs':runs})['runs']
  calendar=contribution_calendar(api,day);errors=api.errors
  # Never replace real, previously valid data with API failures or empty placeholders.
  fresh={'repos':repos,'pushes':pushes,'languages':dict(langs),'runs':runs,'calendar':calendar}
  # A legitimate empty response can be accepted for pushes/runs, but not for the core
  # profile/repository/calendar data without corroboration.
  healthy_repos=isinstance(repos,list) and bool(repos) and not any('users/'+USER+'/repos' in e for e in errors)
  healthy_calendar=bool(calendar) and not any('GraphQL contribution calendar' in e for e in errors)
  if not healthy_repos: fresh['repos']=[]
  if not healthy_calendar: fresh['calendar']={}
  if any('users/'+USER+'/events/public' in e for e in errors):fresh['pushes']=[]
  if any('/languages' in e for e in errors):fresh['languages']={}
  if any('/actions/runs' in e for e in errors):fresh['runs']=[]
  if not healthy_repos and not cache.get('repos'):
   print('ERROR: No repository data; retaining previously generated SVGs.');sys.exit(2)
  if not healthy_calendar and not cache.get('calendar'):
   print('WARNING: Contribution calendar unavailable; preserving other valid statistics and marking streak unavailable.')
   for err in errors:
    if 'GraphQL' in err: print('  '+err)

  failed={'repos':not healthy_repos,'calendar':not healthy_calendar,
          'pushes':any('users/'+USER+'/events/public' in e for e in errors),
          'languages':not healthy_repos or any('/languages' in e for e in errors),
          'runs':any('/actions/runs' in e for e in errors)}
  for key in ('repos','pushes','languages','runs','calendar'):
   if failed[key] and cache.get(key):
    fresh[key]=cache[key]
    print('Using cached '+key+' (last valid snapshot)')
  repos=fresh['repos'];pushes=fresh['pushes'];langs=collections.Counter(fresh['languages']);runs=fresh['runs'];calendar=fresh['calendar']
  # Persist the effective fallback values, never overwrite the cache with failed responses.
  # An empty but successful events response is allowed, while failed requests retain prior values.
  snapshot={'schema':1,'user':USER,'last_checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),
   'last_fresh_repos_at':dt.datetime.now(dt.timezone.utc).isoformat() if healthy_repos else cache.get('last_fresh_repos_at'),
   'last_fresh_calendar_at':dt.datetime.now(dt.timezone.utc).isoformat() if healthy_calendar else cache.get('last_fresh_calendar_at'),**fresh}
  atomic_json(CACHE,snapshot)
 snapshot_note=None
 if not args.offline and (not healthy_repos or not healthy_calendar):
  stamp=(snapshot.get('last_fresh_calendar_at') or 'unknown')[:10]
  snapshot_note='Cached GitHub data · last verified '+stamp
 generate(theme,day,repos,pushes,langs,runs,errors,calendar,snapshot_note=snapshot_note,variant=variant,last_checked=None if args.offline else snapshot.get('last_fresh_calendar_at'))
 validate_cards()
 print(f'Generated and validated 7 local SVG cards ({theme}, {variant}); API warnings: {len(errors)}')
 for error in errors[:8]:print('  Warning:',error)
if __name__=='__main__':main()
