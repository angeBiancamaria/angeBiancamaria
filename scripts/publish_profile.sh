#!/usr/bin/env bash
# This script resets the disposable Actions checkout; never run it on a local clone.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${GITHUB_REF:-} == refs/heads/main ]] || { echo 'CI main checkout only' >&2; exit 2; }
mode=${1:?mode required}
case "$mode" in
 quote|monthly) git config user.name 'angeBiancamaria'; git config user.email '129753970+angeBiancamaria@users.noreply.github.com';;
 *) git config user.name 'github-actions[bot]'; git config user.email '41898282+github-actions[bot]@users.noreply.github.com';;
esac
for attempt in 1 2 3; do
  git fetch origin main
  git reset --hard origin/main
  case "$mode" in
    quote)
      python3 scripts/publish_daily_quote.py
      git add -- README.md stats/quotes_history.txt stats/quotes_stats.txt stats/top_quotes.txt stats/delay_log.txt img/daily_quote.svg img/quote_leaderboard.svg img/contact.svg img/contact_email.svg img/contact_linkedin.svg
      [[ ! -f img/monthly_latest.svg ]] || git add -- img/monthly_latest.svg
      message='chore: update daily quote';;
    monthly)
      python3 scripts/quote_observatory.py --monthly
      git add -- README.md img/quote_leaderboard.svg img/contact.svg img/contact_email.svg img/contact_linkedin.svg
      [[ ! -d img/monthly ]] || git add -- img/monthly
      [[ ! -f img/monthly_latest.svg ]] || git add -- img/monthly_latest.svg
      message='chore: archive monthly summary';;
    seasonal)
      if [[ ${PREVIEW:-auto} == auto ]]; then python3 scripts/seasonal.py; else python3 scripts/seasonal.py --theme "$PREVIEW"; fi
      python3 scripts/recolor_profile.py
      python3 scripts/developer_cards.py --cached-only
      git add -- README.md img/seasonal img/behind_the_code.svg img/developer_profile.svg img/learning_lab.svg img/technology_arsenal.svg img/daily_quote.svg img/quote_leaderboard.svg img/contact.svg img/contact_email.svg img/contact_linkedin.svg img/featured_project.svg img/developer/*.svg img/developer/data.json
      [[ ! -f img/monthly_latest.svg ]] || git add -- img/monthly_latest.svg
      message='chore: apply seasonal profile skin';;
    developer)
      if [[ ${GITHUB_EVENT_NAME:-} == schedule ]]; then python3 scripts/developer_cards.py --tick; else python3 scripts/developer_cards.py; fi
      git add -- img/developer/*.svg img/developer/data.json stats/developer_cards_cache.json
      message='chore: refresh protected developer cards';;
    featured)
      python3 scripts/featured_project.py
      git add -- README.md img/featured_project.svg stats/featured_project_cache.json
      message='chore: rotate featured project';;
    quality)
      : "${QUALITY_INPUT:?measurement file required}" "${QUALITY_SHA:?tested commit required}"
      if ! git merge-base --is-ancestor "$QUALITY_SHA" HEAD || ! git diff --quiet "$QUALITY_SHA" HEAD -- scripts tests config .github/workflows; then
        echo 'Source changed since measurement; newer CI run must publish its own result.'; exit 0
      fi
      python3 - "$QUALITY_INPUT" "$QUALITY_SHA" <<'PYCODE'
import json,sys
with open(sys.argv[1], encoding='utf-8') as f: data=json.load(f)
if data['source_sha'] != sys.argv[2]: raise SystemExit('Measurement SHA mismatch')
PYCODE
      python3 scripts/profile_signals.py publish --input "$QUALITY_INPUT"
      git add -- README.md stats/quality_latest.json img/engineering_quality.svg img/profile_reach.svg
      message='chore: publish measured engineering quality';;
    *) echo "Unknown mode: $mode" >&2; exit 2;;
  esac
  if [[ "$mode" != quality ]]; then python3 scripts/profile_history.py "$mode"; fi
  if [[ "$mode" == seasonal ]]; then
    for path in img/engineering_quality.svg img/profile_reach.svg; do
      [[ ! -f "$path" ]] || git add -- "$path"
    done
  fi
  if [[ "$mode" == monthly ]]; then
    python3 scripts/profile_report.py --monthly
  elif [[ "$mode" == seasonal || "$mode" == quote ]]; then
    python3 scripts/profile_report.py
  fi
  for path in stats/history stats/summaries img/profile_monthly img/profile_monthly_latest.svg; do
    [[ ! -e "$path" ]] || git add -- "$path"
  done
  if [[ "$mode" == monthly || "$mode" == seasonal || "$mode" == quote ]]; then git add -- README.md; fi
  # Validate staged generated files before publication. No secret or unrelated files are staged.
  python3 - <<'PY'
import json, subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
for name in subprocess.check_output(['git','diff','--cached','--name-only','-z']).decode().split('\0'):
    if name.endswith('.svg'): ET.parse(name)
    if name.endswith('.json'): json.loads(Path(name).read_text(encoding='utf-8'))
PY
  if git diff --cached --quiet; then echo 'No changes'; exit 0; fi
  git commit -m "$message"
  if git push origin HEAD:main; then exit 0; fi
  if [[ $attempt -lt 3 ]]; then sleep "$((attempt * 5))"; fi
done
echo 'Could not publish after three attempts; no force push performed' >&2
exit 1
