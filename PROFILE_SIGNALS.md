# Profile Signals

## Installation

Overlay the files in this archive on the existing profile repository, after pulling the latest main. Run `python -m unittest discover -s tests -v`. Commit the code, then run **Profile tests** on `main` if the push did not already trigger it. The generated images, README section, cache and journal are published automatically. No new scheduled workflow is introduced.

## Engineering quality

- Actual unittest results (passed, failed, skipped and expected failures are distinguished).
- Coverage.py line coverage of `scripts/`, excluding the measurement driver. It measures the test process only; subprocess execution is not included. It is not coverage of other repositories.
- Ruff diagnostics using selected correctness rules `E9,F63,F7,F82`. Zero findings is not a guarantee of defect-free code, nor an overall quality grade. A missing linter is N/A and fails the CI measurement gate. Findings are informational; test failures fail CI.
- A timestamp and the tested commit SHA identify the measurement. PR jobs have read-only repository permissions; only main measurements are published. If source/config/workflows changed since measurement, publication is skipped. Publishing uses the existing retry-safe publication script.
- `stats/quality_latest.json` stores the latest measurement. `stats/history/quality/YYYY-MM.json` keeps one record per tested commit per local month; repeated publication cannot duplicate it. Monthly summaries use the last measurement of each month; no older measurements are invented.

## Profile reach

The seasonal SVG is a decorative companion to the direct Komarev badge. Do not fetch the badge via a scheduled script: requests increment the service's counter. It does not count distinct people and GitHub's image cache affects results. The actual number comes from the service when the badge loads. No view count is written to history, because this endpoint has no documented read-only count API. Seasonal changes recolor the companion and change the badge accent without making an automated request to it.

## Local measurement (optional)

Install coverage and Ruff with `python -m pip install coverage==7.13.3 ruff==0.11.13`. In PowerShell, from a clean checkout:

```powershell
python scripts/profile_signals.py measure --output "$env:TEMP/profile-quality.json" --sha (git rev-parse HEAD)
```

This writes a local measurement outside the repo. Do not run `publish_profile.sh` locally: it is deliberately restricted to disposable GitHub Actions checkouts. Local unit tests need neither Ruff nor coverage installed.
