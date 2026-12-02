"""One-time guarded migration. Run from the repository root with Python 3.10+."""
from pathlib import Path
import ast
import re
from profile_cards import ROOT, NAMES, current_theme, migrate, render_all, write


def patch_seasonal(source):
    marker='    # PROFILE_CARDS: skip legacy technology labels after migration\n'
    call='    # PROFILE_CARDS: render using the actual selected theme\n'
    if marker not in source:
        anchor="    for index,base in enumerate(['Frontend:','Backend:','framework/librairie:','Tools:']):"
        if source.count(anchor)!=1:raise ValueError('Unexpected seasonal.py technology-label loop; no migration written')
        source=source.replace(anchor,marker+'    if "<!-- PROFILE_CARDS_START:technology_arsenal -->" in readme:\n        return readme\n'+anchor,1)
    if call not in source:
        anchor="    readme.write_text(s,encoding='utf-8')"
        if source.count(anchor)!=1:raise ValueError('Unexpected seasonal.py README write; no migration written')
        source=source.replace(anchor,call+'    from profile_cards import refresh\n    s = refresh(ROOT, s, theme)\n'+anchor,1)
    ast.parse(source)
    return source


def patch_workflow(source):
    paths=' '.join(f'img/{n}.svg' for n in NAMES)
    if paths in source or 'bash scripts/publish_profile.sh seasonal' in source:return source
    candidates=list(re.finditer(r'(?m)^([ \t]*git add [^\n]*README\.md[^\n]*)$',source))
    if len(candidates)!=1:raise ValueError('Unexpected seasonal.yml git add; no migration written')
    m=candidates[0]
    return source[:m.end()]+' '+paths+source[m.end():]


def install(root=ROOT):
    readme=root/'README.md'; seasonal=root/'scripts/seasonal.py'; workflow=root/'.github/workflows/seasonal.yml'
    # Validate all inputs and render everything before touching existing files.
    old=readme.read_text(encoding='utf-8'); updated=migrate(old)
    new_seasonal=patch_seasonal(seasonal.read_text(encoding='utf-8'))
    new_workflow=patch_workflow(workflow.read_text(encoding='utf-8'))
    cards=render_all(root,current_theme(old))
    for name,value in cards.items():write(root/'img'/f'{name}.svg',value)
    write(seasonal,new_seasonal);write(workflow,new_workflow);write(readme,updated)
    print('Four cards generated; Seasonal integrated. Review git diff before committing.')

if __name__=='__main__':install()
