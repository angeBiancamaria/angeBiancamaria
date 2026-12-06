"""Refresh theme-dependent modules with existing data only; no quote or project rotation."""
from pathlib import Path
from seasonal import active_theme
from daily_quote import run as quote
from quote_observatory import run as observatory
from featured_project import recolor
from profile_signals import render as signals

ROOT = Path(__file__).resolve().parents[1]

def run(root=ROOT):
    theme = active_theme((root/'README.md').read_text(encoding='utf-8'))
    quote(root, theme)
    observatory(root, theme=theme)
    recolor(root, theme)
    signals(root, theme)

if __name__ == '__main__': run()
