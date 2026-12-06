"""Measured Python quality and an unpolled, live profile-view badge."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from profile_history import atomic, put, read_json, summaries
from quote_observatory import Card, MUTED, WHITE, contact_heading, marker_span, write
from seasonal import PALETTES, active_theme

ROOT = Path(__file__).resolve().parents[1]
START, END = '<!-- PROFILE_SIGNALS_START -->', '<!-- PROFILE_SIGNALS_END -->'
CACHE = 'stats/quality_latest.json'
IMAGE = 'img/engineering_quality.svg'
REACH = 'img/profile_reach.svg'
RULES = 'E9,F63,F7,F82'


def measure(root, sha):
    """Run the actual test suite with line coverage, and collect selected Ruff diagnostics."""
    import coverage
    cov = coverage.Coverage(source=[str(root/'scripts')], omit=['*/profile_signals.py'], data_file=None)
    cov.start()
    try:
        suite = unittest.defaultTestLoader.discover(str(root/'tests'))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    finally:
        cov.stop()
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)/'coverage.json'
        cov.json_report(outfile=str(path))
        totals = json.loads(path.read_text(encoding='utf-8'))['totals']
    try:
        lint = subprocess.run([sys.executable, '-m', 'ruff', 'check', '--isolated', '--select', RULES,
                               '--output-format', 'json', 'scripts', 'tests'], cwd=root,
                              capture_output=True, text=True, timeout=90)
        findings = json.loads(lint.stdout) if lint.returncode in (0,1) else None
        if not isinstance(findings, list): findings = None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        findings = None
    now = dt.datetime.now(dt.timezone.utc)
    skipped = len(result.skipped)
    failures = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    return {'schema':1, 'source_sha':sha, 'observed_at':now.isoformat(timespec='seconds'),
            'tests':{'total':result.testsRun, 'passed':max(0,result.testsRun-skipped-failures-len(result.expectedFailures)),
                     'failed':failures,'skipped':skipped,'expected_failures':len(result.expectedFailures),
                     'success':result.wasSuccessful()},
            'coverage':{'covered_lines':totals['covered_lines'],'statements':totals['num_statements'],
                        'percent':round(totals['percent_covered'],1), 'scope':'scripts; in-process; excludes measurement driver'},
            'ruff':{'rules':RULES,'findings':None if findings is None else len(findings)},
            'python':f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}'}


def validate(data):
    if data.get('schema') != 1 or not re.fullmatch(r'[0-9a-f]{40}',data.get('source_sha','')):
        raise ValueError('Invalid quality snapshot')
    when=dt.datetime.fromisoformat(data['observed_at'])
    if when.tzinfo is None: raise ValueError('Missing observation timezone')
    t,c,r=data['tests'],data['coverage'],data['ruff']
    for value in (t['total'],t['passed'],t['failed'],t['skipped'],t['expected_failures'],c['covered_lines'],c['statements']):
        if type(value) is not int or value<0: raise ValueError('Invalid quality metric')
    if t['passed']+t['failed']+t['skipped']+t['expected_failures']!=t['total'] or c['covered_lines']>c['statements']:
        raise ValueError('Inconsistent quality metrics')
    if not 0<=c['percent']<=100 or r['rules']!=RULES or (r['findings'] is not None and (type(r['findings']) is not int or r['findings']<0)):
        raise ValueError('Invalid coverage or lint metric')
    return when


def card(data, theme):
    when=validate(data); t,c,r=data['tests'],data['coverage'],data['ruff']
    svg=Card(250, theme, 'ENGINEERING QUALITY', 'Python · profile repository')
    good='#7ee787'; warning='#e6b66f'; bad='#f08080'
    values=[(f"{t['passed']}/{t['total']}", 'Tests passed', good if t['success'] and t['passed']==t['total'] else (bad if not t['success'] else warning),
             f"{t['failed']} failed · {t['skipped']} skipped"),
            (f"{c['percent']:.1f}%", 'Line coverage', svg.accent, f"{c['covered_lines']}/{c['statements']} statements"),
            ('N/A' if r['findings'] is None else str(r['findings']), 'Ruff findings', warning if r['findings'] is None or r['findings'] else good,
             'Selected correctness rules')]
    for i,(value,label,color,detail) in enumerate(values):
        x=28+i*258
        svg.rect(x,63,248,112)
        svg.text(x+13,87,label,12,MUTED)
        svg.text(x+13,125,value,29,color,True)
        svg.text(x+13,151,detail,11,MUTED)
        if i==1:
            svg.rect(x+13,160,222,5,'#273445',2)
            if c['percent']: svg.rect(x+13,160,222*c['percent']/100,5,svg.accent,2)
    svg.text(28,192,'Coverage: scripts, in-process only · No overall quality grade',11,MUTED)
    svg.footer(f"Measured {when.astimezone(dt.timezone.utc):%Y-%m-%d %H:%M} UTC · {data['source_sha'][:7]}", 'Verified snapshot')
    return svg.finish()


def reach_card(theme):
    accent, _, tint, _ = PALETTES[theme]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="310" height="58" viewBox="0 0 310 58" role="img" aria-label="Profile reach">
  <rect x="1" y="1" width="308" height="56" rx="12" fill="#0d1117" stroke="{accent}"/>
  <rect x="8" y="8" width="42" height="42" rx="9" fill="{tint}"/>
  <g stroke="{accent}" fill="none" stroke-width="1.7"><path d="M16 29 Q29 13 42 29 Q29 45 16 29Z"/><circle cx="29" cy="29" r="5"/></g>
  <g font-family="Arial,sans-serif"><text x="62" y="24" font-size="13" font-weight="700" letter-spacing="1" fill="{accent}">PROFILE REACH</text><text x="62" y="41" font-size="11" fill="#aab6c5">Profile views · live badge requests</text></g>
</svg>"""+'\n'


def views_badge(theme):
    # Do NOT fetch this URL from automation: the service increments on requests.
    return 'https://komarev.com/ghpvc/?'+urlencode({'username':'angeBiancamaria','label':'VIEWS','style':'for-the-badge','color':PALETTES[theme][0][1:]})


def render(root=ROOT, theme=None):
    data=read_json(root/CACHE)
    if not data: return False
    path=root/'README.md'; text=path.read_text(encoding='utf-8')
    theme=theme or active_theme(text)
    span=marker_span(text,START,END)
    if span: text=text[:span[0]]+text[span[1]:].lstrip('\n')
    h=contact_heading(text)
    block='\n'.join([START,'## 📡 Profile Signals','','![Engineering quality: measured tests, line coverage and selected lint findings](./'+IMAGE+')','',
                     '<p align="center">',f'  <img src="./{REACH}" alt="Profile reach" height="58" />',f'  <img height="30" src="{views_badge(theme).replace("&","&amp;")}" alt="Profile views counter (requests, not unique visitors)" />','</p>',
                     '', '<p align="center"><sub>Profile views are badge requests, not unique visitors.</sub></p>','','---',END,'',''])
    write(root/IMAGE,card(data,theme))
    write(root/REACH,reach_card(theme))
    write(path,text[:h.start()]+block+text[h.start():])
    return True


def publish(root, data):
    when=validate(data)
    old=read_json(root/CACHE)
    # A delayed/retried CI run may not replace a more recent measurement.
    if old and validate(old)>when: return False
    atomic(root/CACHE,data)
    event={'id':data['source_sha'],'date':when.astimezone(ZoneInfo('Europe/Paris')).date().isoformat(),**data}
    # One record per measured commit per local month; repeated publication is idempotent.
    put(root,'quality',[event]); summaries(root)
    render(root)
    return True


def main():
    p=argparse.ArgumentParser(); subs=p.add_subparsers(dest='mode',required=True)
    m=subs.add_parser('measure');m.add_argument('--output',type=Path,required=True);m.add_argument('--sha',required=True)
    pub=subs.add_parser('publish');pub.add_argument('--input',type=Path,required=True)
    gate=subs.add_parser('gate');gate.add_argument('--input',type=Path,required=True)
    subs.add_parser('render')
    args=p.parse_args()
    if args.mode=='measure':
        data=measure(ROOT,args.sha);validate(data);atomic(args.output,data)
    elif args.mode=='publish': publish(ROOT,read_json(args.input))
    elif args.mode=='gate':
        data=read_json(args.input);validate(data)
        # Findings are reported, not silently turned into a grade. Test failures fail CI.
        raise SystemExit(0 if data['tests']['success'] and data['ruff']['findings'] is not None else 1)
    else:render(ROOT)


if __name__=='__main__':main()
