"""Four local, self-contained seasonal SVG profile cards (standard library only)."""
from __future__ import annotations
import argparse
import datetime as dt
import json
import math
from pathlib import Path
import re
import textwrap
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from seasonal import PALETTES, SECTION_BASE, SECTION_THEMES, theme_for

ROOT = Path(__file__).resolve().parents[1]
WHITE, MUTED, PANEL = '#e6edf3', '#aab6c5', '#161e29'
NAMES = ('behind_the_code', 'developer_profile', 'learning_lab', 'technology_arsenal')
START = '<!-- PROFILE_CARDS_START:'
END = '<!-- PROFILE_CARDS_END:'


def load(root, name):
    return json.loads((root / 'config' / f'{name}.json').read_text(encoding='utf-8'))


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding='utf-8') != content:
        path.write_text(content, encoding='utf-8')


class Card:
    def __init__(self, height, theme, title, right, description):
        self.h = height
        self.a, self.b, tint, _ = PALETTES[theme]
        self.p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="820" height="{height}" viewBox="0 0 820 {height}" role="img" aria-labelledby="title desc">',
                  f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
                  f'<rect x="1" y="1" width="818" height="{height-2}" rx="17" fill="#0d1117" stroke="{self.a}"/>',
                  f'<rect x="12" y="12" width="796" height="{height-24}" rx="12" fill="{tint}" opacity=".23"/>', '<g font-family="Arial,sans-serif">']
        self.text(28, 33, title, 14, self.a, True)
        self.text(792, 33, right, 12, MUTED, anchor='end')
        self.line(48)

    def text(self, x, y, value, size=14, color=WHITE, bold=False, anchor='start'):
        self.p.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{700 if bold else 400}" text-anchor="{anchor}">{escape(str(value))}</text>')

    def rect(self, x,y,w,h, fill=PANEL, r=8):
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"/>')

    def line(self,y):
        self.p.append(f'<path d="M28 {y} H792" stroke="#30363d"/>')

    def footer(self,left,right):
        self.line(self.h-40)
        self.text(28,self.h-18,left,11,MUTED)
        self.text(792,self.h-18,right,11,self.a,anchor='end')

    def finish(self):
        return '\n'.join(self.p + ['</g></svg>'])+'\n'


def wrap(s, width):
    return textwrap.wrap(str(s),width,break_long_words=True,break_on_hyphens=False) or ['']


def edition(theme):
    return theme.title()+' Edition'


def logo(card, icons, key, x,y,size):
    # Paths are local Simple Icons brand symbols, not embedded fonts or network images.
    data=icons.get(key)
    if not data:
        card.text(x+size/2,y+size*.7,'<>',size*.46,card.a,True,'middle')
        return
    x0,y0,x1,y1=data['bounds']; scale=size/max(x1-x0,y1-y0)
    tx=x+(size-(x1-x0)*scale)/2-x0*scale
    ty=y+(size-(y1-y0)*scale)/2+y1*scale
    card.p.append(f'<path d="{escape(data["path"])}" transform="translate({tx:.4f} {ty:.4f}) scale({scale:.6f} {-scale:.6f})" fill="{data["color"]}"/>')


def behind(profile,theme):
    data=profile['about']; pillars=data['pillars']; intro=wrap(data['intro'],85)
    cols=2; start=78+len(intro)*20; row_h=89
    # Two-column layout is easier to read on phones than four tiny columns.
    details=[(p,wrap(' · '.join(p['lines']),44)) for p in pillars]
    row_h=max(89, 49+19*max((len(lines) for _,lines in details),default=1))
    h=start+math.ceil(len(pillars)/cols)*row_h+55
    c=Card(h,theme,'BEHIND THE CODE','A little about me',data['intro']+' '+data['footer'])
    for i,line in enumerate(intro):c.text(28,76+i*20,line,15)
    marks=['M-8 -7 L-15 0 L-8 7 M8 -7 L15 0 L8 7 M4 -11 L-4 11','M-9 -8 H9 Q14 -8 16 6 Q16 12 10 8 L5 3 H-5 L-10 8 Q-16 12 -16 6 Q-14 -8 -9 -8 M-11 -1 H-3 M-7 -5 V3 M7 -2 H8 M11 2 H12','M-13 -8 L0 -13 L13 -8 V8 L0 13 L-13 8 Z M-13 -8 L0 -2 L13 -8 M0 -2 V13','M-10 -10 H10 V10 H-10 Z M-5 -15 V-10 M5 -15 V-10 M-5 10 V15 M5 10 V15 M-15 -5 H-10 M-15 5 H-10 M10 -5 H15 M10 5 H15 M-4 -4 H4 V-4 Z']
    for i,(p,lines) in enumerate(details):
        x=28+(i%cols)*388;y=start+(i//cols)*row_h
        c.rect(x,y,376,row_h-9)
        c.p.append(f'<g transform="translate({x+27} {y+30})" stroke="{c.a}" fill="none" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="{marks[i%4]}"/></g>')
        c.text(x+54,y+27,p['title'],16,c.a,True)
        for j,line in enumerate(lines):c.text(x+54,y+47+j*19,line,13,MUTED)
    c.footer(data['footer'],edition(theme))
    return c.finish()


def editor_lines(profile):
    obj={k:v for k,v in profile.items() if k!='about'}
    # Keep keys valid JS even when the user changes the JSON configuration.
    raw=json.dumps(obj,ensure_ascii=False,indent=2)
    raw=re.sub(r'(?m)^(\s*)"([A-Za-z_$][\w$]*)":',r'\1\2:',raw)
    return ('const developer = '+raw+';').splitlines()


def editor(profile,theme):
    lines=editor_lines(profile); a,b,tint,_=PALETTES[theme]
    # Monospace positions are fixed, so the reveal and cursor match exactly.
    width=820; char=9; leading=23; x=68; first=82
    max_chars=max(len(s) for s in lines)
    if max_chars>79:
        raise ValueError('Developer profile contains a line longer than 79 characters; shorten the JSON value.')
    h=first+leading*(len(lines)-1)+62
    speed=.027; pause=7; total_chars=sum(max(1,len(s)) for s in lines)
    duration=total_chars*speed+pause
    p=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{h}" viewBox="0 0 {width} {h}" role="img" aria-labelledby="title desc">',
       '<title id="title">Developer profile — animated code editor</title>',f'<desc id="desc">{escape(chr(10).join(lines))}</desc>',
       f'<rect x="1" y="1" width="818" height="{h-2}" rx="17" fill="#0d1117" stroke="{a}"/>',f'<rect x="12" y="12" width="796" height="{h-24}" rx="12" fill="{tint}" opacity=".23"/>',
       f'<path d="M12 52 H808 M12 {h-40} H808" stroke="#30363d"/>',
       '<circle cx="31" cy="32" r="5" fill="#ff605c"/><circle cx="49" cy="32" r="5" fill="#ffbd44"/><circle cx="67" cy="32" r="5" fill="#00ca4e"/>',
       '<g font-family="monospace" font-size="15" xml:space="preserve">',
       '<text x="410" y="36" text-anchor="middle" fill="#aab6c5">developer.ts</text>',f'<text x="790" y="36" text-anchor="end" fill="{a}" font-size="12">TypeScript</text>']
    elapsed=0; positions=[]
    for i,line in enumerate(lines):
        y=first+i*leading; n=len(line)
        p.append(f'<text x="44" y="{y}" text-anchor="end" fill="#8291a3" font-size="12">{i+1}</text>')
        if n:
            # Static fallback is fully visible; supported browsers animate from 0.
            times=[0.0]+([elapsed/duration] if elapsed else [])+[(elapsed+k*speed)/duration for k in range(1,n+1)]+[1.0]
            vals=[0]+([0] if elapsed else [])+[k*char for k in range(1,n+1)]+[n*char]
            p.append(f'<clipPath id="line{i}"><rect x="{x}" y="{y-17}" width="{n*char+1}" height="23"><animate attributeName="width" values="{";".join(str(v+1 if v else 0) for v in vals)}" keyTimes="{";".join(f"{v:.7f}" for v in times)}" calcMode="discrete" dur="{duration:.6f}s" repeatCount="indefinite"/></rect></clipPath>')
            tokens=re.split(r'("(?:\\.|[^"\\])*"|\bconst\b|\bdeveloper\b)',line)
            pos=0; p.append(f'<g clip-path="url(#line{i})">')
            for token in tokens:
                if not token:continue
                color='#a5d6a7' if token.startswith('"') else '#c792ea' if token=='const' else a if token=='developer' else WHITE
                p.append(f'<text x="{x+pos*char}" y="{y}" fill="{color}" textLength="{len(token)*char}" lengthAdjust="spacingAndGlyphs">{escape(token)}</text>');pos+=len(token)
            p.append('</g>')
        for k in range(max(1,n)):
            positions.append((elapsed+k*speed,x+k*char,y-14))
        elapsed+=max(1,n)*speed
    positions += [(elapsed,x+len(lines[-1])*char,first+(len(lines)-1)*leading-14),(duration,x+len(lines[-1])*char,first+(len(lines)-1)*leading-14)]
    keys=';'.join(f'{t/duration:.7f}' for t,_,_ in positions)
    p.append(f'<rect x="{positions[-1][1]}" y="{positions[-1][2]}" width="7" height="17" rx="1" fill="{a}">')
    for attribute,index in [('x',1),('y',2)]:
        p.append(f'<animate attributeName="{attribute}" values="{";".join(str(v[index]) for v in positions)}" keyTimes="{keys}" calcMode="discrete" dur="{duration:.6f}s" repeatCount="indefinite"/>')
    p.append('<animate attributeName="opacity" values="1;1;0;0;1" keyTimes="0;.49;.5;.99;1" dur="1s" repeatCount="indefinite"/></rect>')
    p.append(f'<text x="28" y="{h-17}" fill="{a}" font-size="11">● Developer profile</text><text x="792" y="{h-17}" fill="#aab6c5" font-size="11" text-anchor="end">UTF-8 · {edition(theme)}</text></g></svg>')
    return '\n'.join(p)+'\n'


def learning(tech,icons,theme):
    items=tech['learning']; cols=3; row_h=81; h=65+math.ceil(len(items)/cols)*row_h+52
    c=Card(h,theme,'LEARNING LAB','Currently exploring',', '.join(i['name'] for i in items))
    for i,item in enumerate(items):
        x=28+i%cols*260;y=65+i//cols*row_h
        c.rect(x,y,244,71);c.rect(x+11,y+12,44,44,'#233042');logo(c,icons,item['icon'],x+20,y+21,26)
        c.text(x+65,y+27,item['name'],15,WHITE,True)
        for j,line in enumerate(wrap(item['description'],24)[:2]):c.text(x+65,y+45+j*14,line,11,MUTED)
    c.footer(f'{len(items)} technologies currently being explored',edition(theme));return c.finish()


def arsenal(tech,icons,theme):
    cats=tech['skills']; heights=[48+math.ceil(len(g['items'])/2)*36 for g in cats]
    pairs=[max(heights[i:i+2])+12 for i in range(0,len(cats),2)]
    h=64+sum(pairs)+49;c=Card(h,theme,'TECHNOLOGY ARSENAL','Languages, frameworks & tools',', '.join(i['name'] for g in cats for i in g['items']))
    for i,g in enumerate(cats):
        x=28+i%2*388;y=64+sum(pairs[:i//2]);c.rect(x,y,376,pairs[i//2]-12)
        c.text(x+14,y+24,g['category'].upper(),12,c.a,True)
        for j,item in enumerate(g['items']):
            xx=x+12+j%2*177;yy=y+34+j//2*36
            c.rect(xx,yy,169,30,'#222d3b',5);logo(c,icons,item['icon'],xx+8,yy+7,16);c.text(xx+32,yy+20,item['name'],12)
    c.footer(f'{sum(len(g["items"]) for g in cats)} technologies · {len(cats)} categories',edition(theme));return c.finish()


def block(name, title, extra=''):
    return f'{START}{name} -->\n{extra}![{title}](./img/{name}.svg)\n{END}{name} -->'


def section_bounds(text,index):
    options={SECTION_BASE[index],*(s[index] for s in SECTION_THEMES.values())}
    hs=list(re.finditer(r'(?m)^##[ \t]+([^\n]+)$',text)); matches=[i for i,h in enumerate(hs) if h.group(1).strip() in options]
    if len(matches)!=1:raise ValueError(f'Expected exactly one {SECTION_BASE[index]} heading')
    i=matches[0];return hs[i].end(),hs[i+1].start() if i+1<len(hs) else len(text)


def replace_marked(text,name,new):
    start=f'{START}{name} -->';end=f'{END}{name} -->'
    if start not in text and end not in text:return None
    if text.count(start)!=1 or text.count(end)!=1 or text.index(start)>text.index(end):raise ValueError(f'Invalid {name} markers')
    return text[:text.index(start)]+new+text[text.index(end)+len(end):]


def migrate(text):
    b=block('behind_the_code','Behind the Code','## 🧩 Behind the Code\n\n')
    changed=replace_marked(text,'behind_the_code',b)
    if changed is None:
        pat=r"(?m)^I['’]m passionate about \*\*creating things\*\*[^\n]*?[ \t]*(?:\n[ \t]*|[ \t]+)I enjoy building, understanding systems, and improving them step by step\.[ \t]*$"
        text,n=re.subn(pat,lambda _:b,text)
        if n!=1:raise ValueError('Original introduction not recognized; README unchanged')
    else:text=changed
    for idx,name,title in [(1,'developer_profile','Animated developer profile'),(3,'learning_lab','Currently learning'),(4,'technology_arsenal','Languages, frameworks and tools')]:
        start,end=section_bounds(text,idx); body=text[start:end]; new=block(name,title)
        changed=replace_marked(body,name,new)
        if changed is not None: text=text[:start]+changed+text[end:];continue
        # Migrate only known content, preserving the seasonal note and section divider.
        if idx==1:
            pattern=r'(?ms)^[ \t]*(?:```(?:\w+)?[ \t]*\n)?[ \t]*const developer = \{.*?(?=^[ \t]*---[ \t]*$|\Z)'
        else:
            pattern=r'(?ms)^(?:\*\*\*Skills\s*:\*\*\*[ \t]*\n\s*)?<table align="center">.*?</table>(?:\s*<table align="center">.*?</table>)*'
        body,n=re.subn(pattern,lambda _:new+'\n\n',body,count=1)
        if n!=1:raise ValueError(f'Legacy {name} content not found; README unchanged')
        text=text[:start]+body+text[end:]
    # Remove exactly the old signature, not the header typing SVG or other text.
    return re.sub(r'(?m)^> \*Creating, learning, and building things that matter\.\*[ \t]*\n(?:\n)?','',text)


def render_all(root,theme):
    profile=load(root,'developer_profile');tech=load(root,'technologies');icons=load(root,'profile_icons')
    return dict(zip(NAMES,[behind(profile,theme),editor(profile,theme),learning(tech,icons,theme),arsenal(tech,icons,theme)]))


def refresh(root,readme,theme):
    updated=migrate(readme); cards=render_all(root,theme)
    for name,value in cards.items():write(root/'img'/f'{name}.svg',value)
    return updated


def current_theme(text):
    a,_=section_bounds(text,1); heading=text[:a].splitlines()[-1].removeprefix('## ').strip()
    for t,v in SECTION_THEMES.items():
        if v[1]==heading:return t
    try:day=dt.datetime.now(ZoneInfo('Europe/Paris')).date()
    except ZoneInfoNotFoundError:day=dt.date.today()
    return theme_for(day)


def main():
    p=argparse.ArgumentParser();p.add_argument('--theme',choices=PALETTES);args=p.parse_args()
    path=ROOT/'README.md'; text=path.read_text(encoding='utf-8');write(path,refresh(ROOT,text,args.theme or current_theme(text)))

if __name__=='__main__':main()
