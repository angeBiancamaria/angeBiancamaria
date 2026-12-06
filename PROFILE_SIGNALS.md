# Profile Signals — Road to 90%

## Installation

Overlay this patch on the current main checkout. It contains source and tests only; it deliberately does not replace README, images, caches, histories, configurations, or archives. Run `python -m unittest discover -s tests -v`. Commit the patch and run Profile tests on main. The existing CI publishes the measured quality card and migrates the view badge into the centered header. No new workflow or cron is introduced. The old `img/profile_reach.svg` can be removed with `git rm --ignore-unmatch img/profile_reach.svg` because it is no longer referenced by the new renderer.

## Quality metrics

- Actual unittest outcomes (passed, failed, skipped and expected failures). An empty suite fails CI.
- Coverage.py reports **line** and **branch** coverage separately, from in-process execution of `scripts/`, excluding the measurement/quality driver `profile_signals.py`, as in the previous line metric. Child-process execution is still excluded. The previous driver imported application modules before Coverage started; the new driver defers those imports until tracing is active. Older measurements undercounted module initialization, so the change in percentage includes a measurement correction, not just additional tests. Added integration tests exercise the original modules against isolated disposable copies, with mocked network calls. Coverage is not an overall quality grade and is not a measurement of other repositories.
- Target: 90% line coverage and 80% branch coverage. These are goals, not enforced coverage thresholds. Selected Ruff correctness rules `E9,F63,F7,F82` must have zero findings; unavailable lint or failing tests also fails CI. Failed measurements can still be published as measured results, not a green quality claim.
- Main-only publication retains the tested SHA, timestamp and history, rejects stale source, and uses the existing retry-safe script. Older snapshots without branch metrics remain valid and display N/A. Monthly reports show the latest measured branch coverage when available.

## Profile views

A single compact Komarev badge is placed under the existing header, not beside Engineering Quality. Its color follows Seasonal; the provider's `flat` style keeps the badge readable without an additional decorative SVG. Requests are not unique visitors; image caching affects results. No automated request, synthetic view count, new workflow, or view history is introduced. A fully custom live shape would require a service that renders it while counting real requests; the provider only exposes limited styling.

## Local measurement

Install `python -m pip install coverage==7.13.3 ruff==0.11.13` (same versions as CI). In PowerShell, from a clean checkout:

```powershell
python scripts/profile_signals.py measure --output "$env:TEMP/profile-quality.json" --details-output "$env:TEMP/profile-coverage-details.json" --sha (git rev-parse HEAD)
```

The optional details JSON contains per-file covered/missing lines and branches, and is written outside the repo. For only the tests, dependencies are not needed. Never run `publish_profile.sh` locally: it intentionally resets a disposable CI checkout.

## Regression fixes

The four missing Profile Signals tests are restored and updated for the single badge. New tests exercise real seasonal generation, cached and offline developer generation, API response validation, history collection, error paths, publication gate and the header migration. Cache projection now checks optional collection types, contribution date/count validity and numeric fields without retaining API metadata. A malformed contribution calendar from GraphQL is rejected instead of becoming a new verified snapshot. Seasonal avoids rewriting unchanged graphics and README content. No historical event is migrated or altered by this patch alone.

## Verified local result

On the supplied December 6 repository snapshot with this patch, Python 3.13.5 and coverage.py 7.13.3: 70/70 tests passed, 1,567/1,686 executable lines (92.9%) and 459/572 branches (80.2%). Ruff was unavailable locally; the existing GitHub CI must verify the selected rules with its pinned Ruff version. The local measurement used a synthetic commit identifier solely for testing the measurement command; no generated metrics or historical data are included in the patch.
