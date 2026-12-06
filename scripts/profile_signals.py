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


ROOT = Path(__file__).resolve().parents[1]
START, END = '<!-- PROFILE_SIGNALS_START -->', '<!-- PROFILE_SIGNALS_END -->'
CACHE = 'stats/quality_latest.json'
IMAGE = 'img/engineering_quality.svg'
VIEWS_START, VIEWS_END = '<!-- PROFILE_VIEWS_START -->', '<!-- PROFILE_VIEWS_END -->'
RULES = 'E9,F63,F7,F82'


def measure(root, sha, details_output=None):
    """Run the actual test suite with line coverage, and collect selected Ruff diagnostics."""
    # Import application modules only after tracing has started (via test discovery).
    import coverage
    cov = coverage.Coverage(source=[str(root/'scripts')], omit=['*/profile_signals.py'], data_file=None, branch=True)
    cov.start()
    try:
        suite = unittest.defaultTestLoader.discover(str(root/'tests'))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    finally:
        cov.stop()
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)/'coverage.json'
        cov.json_report(outfile=str(path))
        report=json.loads(path.read_text(encoding='utf-8'))
        totals=report['totals']
        if details_output is not None:
            from profile_history import atomic
            atomic(details_output,report)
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
                     'success':result.wasSuccessful() and result.testsRun>0},
            'coverage':{'covered_lines':totals['covered_lines'],'statements':totals['num_statements'],
                        'percent':round(100*totals['covered_lines']/totals['num_statements'],1) if totals['num_statements'] else 0.0,
                        'branch':{'covered':totals['covered_branches'],'total':totals['num_branches'],
                                  'percent':round(100*totals['covered_branches']/totals['num_branches'],1) if totals['num_branches'] else None},
                        'scope':'scripts; in-process; excludes measurement driver'},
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
    expected_lines=round(100*c['covered_lines']/c['statements'],1) if c['statements'] else 0.0
    if c['percent']!=expected_lines or r['rules']!=RULES or (r['findings'] is not None and (type(r['findings']) is not int or r['findings']<0)):
        raise ValueError('Invalid coverage or lint metric')
    branch=c.get('branch')
    if branch is not None:
        covered,total=branch['covered'],branch['total']
        if type(covered) is not int or type(total) is not int or not 0<=covered<=total:
            raise ValueError('Invalid branch counts')
        expected=round(100*covered/total,1) if total else None
        if branch['percent']!=expected: raise ValueError('Inconsistent branch coverage')
    return when


def card(data, theme):
    from quote_observatory import Card, MUTED
    when=validate(data); t,c,r=data['tests'],data['coverage'],data['ruff']
    svg=Card(270, theme, 'ENGINEERING QUALITY', 'Python · profile repository')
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
    branch=c.get('branch',{}).get('percent')
    svg.text(28,192,'Branch coverage: '+('N/A' if branch is None else f'{branch:.1f}%')+' · Line coverage target: 90%',12,svg.accent)
    svg.text(28,213,'Coverage: scripts, in-process only · No overall quality grade',11,MUTED)
    svg.footer(f"Measured {when.astimezone(dt.timezone.utc):%Y-%m-%d %H:%M} UTC · {data['source_sha'][:7]}", 'Verified snapshot')
    return svg.finish()


def views_badge(theme):
    from seasonal import PALETTES
    # Never fetch this URL in automation: it increments the live counter.
    return 'https://komarev.com/ghpvc/?'+urlencode({'username':'angeBiancamaria','label':'Profile views','style':'flat','color':PALETTES[theme][0][1:]})


def insert_views(text, theme):
    """Keep one badge, inside the existing centered introduction if possible."""
    from quote_observatory import marker_span
    span=marker_span(text,VIEWS_START,VIEWS_END)
    if span:
        text=text[:span[0]]+text[span[1]:].lstrip('\n')
    badge=f'<img src="{views_badge(theme).replace("&","&amp;")}" alt="Profile views (badge requests, not unique visitors)" />'
    block=f'{VIEWS_START}\n{badge}\n{VIEWS_END}\n'
    # The actual profile has its capsule and typing SVG in the first centered div.
    intro=re.search(r'<div align="center">(?:(?!</div>).)*capsule-render(?:(?!</div>).)*</div>',text,re.S)
    if intro:
        at=intro.end()-len('</div>')
        return text[:at]+block+text[at:]
    # For a customized profile, use a self-contained centered block before other sections.
    anchor=text.find('<!-- SEASONAL_TEXT_START -->')
    at=anchor if anchor>=0 else 0
    return text[:at]+block.replace(badge,f'<p align="center">{badge}</p>')+'\n'+text[at:]


def render(root=ROOT, theme=None):
    from profile_history import read_json
    from quote_observatory import contact_heading, marker_span, write
    from seasonal import active_theme
    data=read_json(root/CACHE)
    if not data: return False
    path=root/'README.md'; text=path.read_text(encoding='utf-8')
    theme=theme or active_theme(text)
    span=marker_span(text,START,END)
    if span: text=text[:span[0]]+text[span[1]:].lstrip('\n')
    text=insert_views(text,theme)
    h=contact_heading(text)
    block='\n'.join([START,'## 📡 Profile Signals','','![Engineering quality: measured tests, line coverage and selected lint findings](./'+IMAGE+')','','---',END,'',''])
    write(root/IMAGE,card(data,theme))
    write(path,text[:h.start()]+block+text[h.start():])
    return True


def publish(root, data):
    from profile_history import atomic, put, read_json, summaries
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
    m=subs.add_parser('measure');m.add_argument('--output',type=Path,required=True);m.add_argument('--sha',required=True);m.add_argument('--details-output',type=Path,help='Optional local coverage JSON (includes per-file missing lines/branches)')
    pub=subs.add_parser('publish');pub.add_argument('--input',type=Path,required=True)
    gate=subs.add_parser('gate');gate.add_argument('--input',type=Path,required=True)
    subs.add_parser('render')
    args=p.parse_args()
    if args.mode=='measure':
        data=measure(ROOT,args.sha,args.details_output);validate(data)
        from profile_history import atomic
        atomic(args.output,data)
    elif args.mode=='publish':
        from profile_history import read_json
        publish(ROOT,read_json(args.input))
    elif args.mode=='gate':
        from profile_history import read_json
        data=read_json(args.input);validate(data)
        # Selected correctness findings, failed tests, empty suites and unavailable lint fail CI.
        raise SystemExit(0 if data['tests']['success'] and data['tests']['total']>0 and data['ruff']['findings']==0 else 1)
    else:render(ROOT)


if __name__=='__main__':main()
